"""Read pinned GGUF metadata and count tokens without loading tensor data."""

from hashlib import sha256
import json
from pathlib import Path
import re
import struct
import subprocess

SCALARS = dict(enumerate(("B", "b", "H", "h", "I", "i", "f", "?", None, None, "Q", "q", "d")))
TEMPLATES = {
    "qwen3:8b": "ae370d884f108d16e7cc8fd5259ebc5773a0afa6e078b11f4ed7e39a27e0dfc4",
    "qwen2.5-coder:7b": "1e65450c30670713aa47fe23e8b9662bdf4065e81cc8e3cbfaa98924fcc0d320",
}


def metadata(path):
    with path.open("rb") as stream:
        def scalar(fmt):
            return struct.unpack("<" + fmt, stream.read(struct.calcsize("<" + fmt)))[0]

        def field(kind):
            if kind == 8:
                return stream.read(scalar("Q")).decode("utf-8", errors="surrogateescape")
            if kind == 9:
                item_type, count = scalar("I"), scalar("Q")
                return [field(item_type) for _ in range(count)]
            return scalar(SCALARS[kind])

        if stream.read(4) != b"GGUF" or scalar("I") not in (2, 3):
            raise ValueError("unsupported GGUF header")
        scalar("Q")  # tensor count
        count = scalar("Q")
        values = {}
        for _ in range(count):
            name = field(8)
            values[name] = field(scalar("I"))
        end = stream.tell()
        stream.seek(0)
        return values, sha256(stream.read(end)).hexdigest()


def pinned_model(root, model, expected):
    name, tag = model.split(":")
    manifest_path = root / "manifests/registry.ollama.ai/library" / name / tag
    data = manifest_path.read_bytes()
    if sha256(data).hexdigest() != expected["digest"]:
        raise ValueError("installed model manifest differs from frozen digest")
    layers = {layer["mediaType"].rsplit(".", 1)[1]: layer for layer in json.loads(data)["layers"]}
    blob = lambda kind: root / "blobs" / layers[kind]["digest"].replace(":", "-")
    template = blob("template").read_bytes()
    template_sha = sha256(template).hexdigest()
    if template_sha != TEMPLATES[model] or layers["template"]["digest"] != f"sha256:{template_sha}":
        raise ValueError("unsupported pinned template")
    weight_size = blob("model").stat().st_size
    if weight_size != layers["model"]["size"]:
        raise ValueError("weight file size differs from manifest")
    values, header_sha = metadata(blob("model"))
    return values, {
        "manifest_sha256": expected["digest"], "template_sha256": template_sha,
        "metadata_prefix_sha256": header_sha, "weight_size_bytes": weight_size,
        "weight_blob_digest_from_manifest": layers["model"]["digest"],
    }


def render(model, messages):
    """Interpret the two hash-pinned no-tools, no-history-thinking template branches."""
    if model not in TEMPLATES or messages[0]["role"] != "system" or messages[-1]["role"] != "user":
        raise ValueError("unsupported template branch")
    if any(m["role"] != ("user" if i % 2 else "assistant") for i, m in enumerate(messages[1:], 1)):
        raise ValueError("expected alternating user and assistant turns")
    qwen3 = model == "qwen3:8b"
    parts = []
    for index, item in enumerate(messages):
        suffix = " /no_think" if qwen3 and index == len(messages) - 1 else ""
        parts.append(f"<|im_start|>{item['role']}\n{item['content']}{suffix}<|im_end|>\n")
    parts.append("<|im_start|>assistant\n")
    if qwen3:
        parts.append("<think>\n\n</think>\n\n")
    return "".join(parts)


# GGML's Qwen2 GPT-2 pre-tokenizer, also used by this Qwen3 GGUF.
PATTERN = r"(?i:'s|'t|'re|'ve|'m|'ll|'d)|[^\r\n\p{L}\p{N}]?\p{L}+|\p{N}| ?[^\s\p{L}\p{N}]+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s+"


def pieces(texts):
    # Perl supplies Unicode general categories and lookahead using its standard
    # regex engine. JSON keeps arbitrary message bytes out of executable text.
    program = r'''
use strict;
use warnings;
use JSON::PP;
binmode STDIN, ':raw';
binmode STDOUT, ':raw';
my $input = decode_json(do { local $/; <STDIN> });
my $pattern = qr/$input->{pattern}/;
my @out;
for my $text (@{$input->{texts}}) {
    my @parts = ($text =~ /($pattern)/g);
    die "pretokenizer dropped input" unless join('', @parts) eq $text;
    push @out, \@parts;
}
print encode_json(\@out);
'''
    return json.loads(subprocess.run(
        ["perl", "-e", program], input=json.dumps({"pattern": PATTERN, "texts": texts}).encode(),
        capture_output=True, check=True, timeout=10,
    ).stdout)


def byte_symbols():
    direct = list(range(33, 127)) + list(range(161, 173)) + list(range(174, 256))
    mapping = {i: chr(i) for i in direct}
    for index, value in enumerate(i for i in range(256) if i not in mapping):
        mapping[value] = chr(256 + index)
    return mapping


def token_count(values, rendered):
    if values.get("tokenizer.ggml.model") != "gpt2" or values.get("tokenizer.ggml.pre") not in ("qwen2", "qwen35"):
        raise ValueError("unsupported GGUF tokenizer")
    vocab = values["tokenizer.ggml.tokens"]
    types = values["tokenizer.ggml.token_type"]
    special = {s for s, kind in zip(vocab, types) if kind in (3, 4)}
    boundaries = re.compile("(" + "|".join(map(re.escape, sorted(special, key=lambda s: (-len(s), s)))) + ")")
    splits = boundaries.split(rendered)
    plain = pieces([part for part in splits if part not in special])
    count = sum(part in special for part in splits)
    count += int(values.get("tokenizer.ggml.add_bos_token", False))
    count += int(values.get("tokenizer.ggml.add_eos_token", False))
    alphabet = byte_symbols()
    ranks = {tuple(merge.split(" ", 1)): i for i, merge in enumerate(values["tokenizer.ggml.merges"])}
    vocab = set(vocab)
    cache = {}
    for line in plain:
        for word in line:
            if word not in cache:
                symbols = [alphabet[b] for b in word.encode()]
                while len(symbols) > 1:
                    candidates = [(ranks[pair], i) for i, pair in enumerate(zip(symbols, symbols[1:])) if pair in ranks]
                    if not candidates:
                        break
                    _, i = min(candidates)
                    symbols[i:i + 2] = [symbols[i] + symbols[i + 1]]
                if not all(s in vocab for s in symbols):
                    raise ValueError("unsupported tokenizer fallback")
                cache[word] = len(symbols)
            count += cache[word]
    return count
