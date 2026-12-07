"""Offline exhaustive fixture accounting for proposed context amendment 1."""

import argparse
from itertools import combinations
import json
from pathlib import Path
import re

from .controller import Benchmark, Reply, act, digest, error, navigate, search, wire
from .offline import byte_symbols, pieces, pinned_model, render, token_count
from .readiness import memory

ROOT = Path(__file__).resolve().parents[3]
START = "<|im_start|>"
END = "<|im_end|>"
ALLOWANCE = 32


def exchange(action, result, terminal_for_request, model):
    last_user_suffix = " /no_think" if model == "qwen3:8b" and terminal_for_request else ""
    return (
        f"{START}assistant\n{wire(action)}{END}\n"
        f"{START}user\n{wire(result)}{last_user_suffix}{END}\n"
    )


def observations(fixture):
    """Enumerate every successful matching query and every finite other reply."""
    queries = set()
    for path, data in fixture.items():
        if not path.endswith(".py"):
            continue
        for line in data.decode().splitlines():
            for start in range(len(line)):
                queries.update(line[start:end] for end in range(start + 1, min(len(line), start + 80) + 1)
                               if line[start:end].strip())
    for query in sorted(queries):
        action = {"action": "search_code", "query": query}
        yield action, search(fixture, query)
    for path in sorted(fixture):
        if path.endswith(".py"):
            action = {"action": "read_file", "path": path}
            yield action, act(fixture, action)
    action = {"action": "list_files"}
    yield action, act(fixture, action)
    for code, operation in (("invalid_action", None), ("truncated", None),
                            ("invalid_query", "search_code"), ("disallowed_path", "read_file"),
                            ("file_too_large", "read_file")):
        yield {"action": "invalid"}, error(code, operation)


def counter(values):
    """Cache complete ordinary fragments, then apply pinned per-piece BPE."""
    if values["tokenizer.ggml.model"] != "gpt2" or values["tokenizer.ggml.pre"] != "qwen2":
        raise ValueError("unsupported tokenizer")
    if any(values.get("tokenizer.ggml.add_" + edge + "_token", False) for edge in ("bos", "eos")):
        raise ValueError("unexpected automatic special token")
    vocab = values["tokenizer.ggml.tokens"]
    types = values["tokenizer.ggml.token_type"]
    special = {s for s, kind in zip(vocab, types) if kind in (3, 4)}
    if not {START, END} <= special:
        raise ValueError("message-boundary sentinels must each be one isolated token")
    boundary = re.compile("(" + "|".join(map(re.escape, sorted(special, key=lambda t: (-len(t), t)))) + ")")
    vocab_set = set(vocab)
    alphabet = byte_symbols()
    ranks = {tuple(merge.split(" ", 1)): i for i, merge in enumerate(values["tokenizer.ggml.merges"])}
    words = {}
    fragments = {}

    def count_word(word):
        if word not in words:
            symbols = [alphabet[b] for b in word.encode()]
            while len(symbols) > 1:
                candidates = [(ranks[pair], i) for i, pair in enumerate(zip(symbols, symbols[1:]))
                              if pair in ranks]
                if not candidates:
                    break
                _, i = min(candidates)
                symbols[i:i + 2] = [symbols[i] + symbols[i + 1]]
            if not set(symbols) <= vocab_set:
                raise ValueError("unsupported tokenizer fallback")
            words[word] = len(symbols)
        return words[word]

    def run(texts):
        split = [boundary.split(text) for text in texts]
        missing = sorted({part for parts in split for part in parts if part not in special
                          and part not in fragments})
        for offset in range(0, len(missing), 1000):
            batch = missing[offset:offset + 1000]
            for original, pretokenized in zip(batch, pieces(batch), strict=True):
                fragments[original] = sum(map(count_word, pretokenized))
        return [sum(1 if piece in special else fragments[piece] for piece in parts) for parts in split]

    return run


def certify(benchmark, model, values):
    count = counter(values)
    fixture = benchmark.fixture
    pairs = list(observations(fixture))
    searches = [r for a, r in pairs if r.get("action") == "search_code" and r["ok"]]
    initial = render(model, benchmark.initial())
    suffix = initial[initial.rindex(START):]
    initial_prefix = initial[:-len(suffix)]
    ordinary_prefix = initial_prefix
    if model == "qwen3:8b":
        terminal_marker = f" /no_think{END}\n"
        if not initial_prefix.endswith(terminal_marker):
            raise ValueError("Qwen3 template or terminal marker changed")
        ordinary_prefix = initial_prefix.removesuffix(terminal_marker) + f"{END}\n"
    no_hit = {"action": "search_code", "query": "\0" * 80}
    no_hit_result = search(fixture, no_hit["query"])
    initial_tokens, ordinary_tokens, suffix_tokens = count([initial, ordinary_prefix, suffix])
    measured_ordinary = []
    measured_terminal = []
    for terminal, target in ((False, measured_ordinary), (True, measured_terminal)):
        for offset in range(0, len(pairs), 512):
            target.extend(count([exchange(a, r, terminal, model) for a, r in pairs[offset:offset + 512]]))

    limits = []
    for terminal, counts in ((False, measured_ordinary), (True, measured_terminal)):
        index = max(range(len(counts)), key=counts.__getitem__)
        # Every allowed Unicode scalar takes at most six bytes after inner JSON
        # quoting (control escape); byte-fallback BPE can never outnumber bytes.
        # The result starts at a special token. Tokenize that fixed suffix
        # exactly and bound only the arbitrary assistant side by bytes.
        whole = exchange(no_hit, no_hit_result, terminal, model)
        split_at = whole.index(f"{START}user\n")
        prefix, fixed = whole[:split_at], whole[split_at:]
        fixed_tokens = count([fixed])[0]
        variable_bytes = len(prefix.encode())
        no_hit_bound = variable_bytes + fixed_tokens
        limits.append({"finite_max": counts[index], "witness": pairs[index][0],
                       "no_hit_assistant_byte_upper_bound": variable_bytes,
                       "no_hit_fixed_result_tokens": fixed_tokens,
                       "no_hit_token_upper_bound": no_hit_bound,
                       "upper_bound": max(counts[index], no_hit_bound)})

    eighth_bound = ordinary_tokens + 6 * limits[0]["upper_bound"] + limits[1]["upper_bound"] + suffix_tokens
    witness_actions = [limits[0]["witness"]] * 6 + [limits[1]["witness"]]
    if all(action["action"] in ("search_code", "read_file", "list_files") for action in witness_actions):
        witness_run = navigate(benchmark, [Reply(wire(a)) for a in witness_actions + [{"action": "finish"}]])
        witness_rendered = render(model, witness_run["messages"][:-2])
        witness_tokens = token_count(values, witness_rendered)
        assert witness_tokens == ordinary_tokens + 6 * limits[0]["finite_max"] + limits[1]["finite_max"] + suffix_tokens
    else:
        witness_tokens = None

    sources = sorted(path for path in fixture if path.endswith(".py"))
    finals = []
    for size in range(len(sources) + 1):
        for paths in combinations(sources, size):
            nav = navigate(benchmark, [Reply(wire({"action": "read_file", "path": p})) for p in paths]
                           + [Reply('{"action":"finish"}')])
            finals.append((paths, render(model, benchmark.final("B", nav)[0])))
    final_counts = count([text for _, text in finals])
    b_index = max(range(len(finals)), key=final_counts.__getitem__)
    a = token_count(values, render(model, benchmark.final("A")[0]))
    reserves = {"navigation": 128, "implementation": 1024}
    bound = max(max(eighth_bound, initial_tokens) + reserves["navigation"],
                max(a, final_counts[b_index]) + reserves["implementation"])
    return {
        "finite_exchange_count": len(pairs), "ordinary_exchange": limits[0],
        "last_exchange": limits[1], "ordinary_initial_tokens": ordinary_tokens,
        "generation_suffix_tokens": suffix_tokens, "initial_request_tokens": initial_tokens,
        "eighth_request_token_upper_bound": eighth_bound, "eighth_witness_tokens": witness_tokens,
        "eighth_witness_actions": witness_actions, "B_source_subsets": len(finals),
        "matching_search_queries": len(searches),
        "largest_search_result_bytes": max(len(wire(result).encode()) for result in searches),
        "B_max_prompt_tokens": final_counts[b_index], "B_max_paths": finals[b_index][0],
        "A_prompt_tokens": a, "request_plus_reserve_upper_bound": bound,
    }



def historical_parity(model, values, digest_expected):
    """Cross-check one saved runtime prompt count per pinned model."""
    controller = ROOT / "work/local/execution-repair/2026-12-05-qwen3-status-filter/controller"
    capture = json.loads((controller / "prompt_audit/complete_messages_explanation.json").read_bytes())
    system, user = [{"role": item["role"], "content": item["content"]}
                    for item in capture["assembled_messages"]]
    if model == "qwen3:8b":
        artifact = controller / "repair/inference.json"
        recorded = json.loads(artifact.read_bytes())
        identity = json.loads((controller / "repair/precheck.json").read_bytes())["digest"]
    else:
        artifact = ROOT / "evals/results/local/coding_tasks_v3_packet.json"
        packet = json.loads(artifact.read_bytes())
        recorded = next(item for item in packet["records"] if item["model"] == model
                        and item["case"] == "coding_v3_status_filter_feature")
        identity = recorded["digest"]
        user = {"role": "user", "content": recorded["prompt"]}
    historical = recorded["metrics"]["prompt_tokens"]
    local = token_count(values, render(model, [system, user]))
    if identity != digest_expected or local != historical:
        raise ValueError("historical tokenizer parity failed")
    return {"artifact": str(artifact.relative_to(ROOT)), "sha256": digest(artifact.read_bytes()),
            "recorded_prompt_tokens": historical, "offline_prompt_tokens": local}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-root", type=Path, required=True)
    parser.add_argument("--gpu-free-mib", type=int, default=7960)
    args = parser.parse_args()
    benchmark = Benchmark.load(ROOT)
    models = {}
    values_by_model = {}
    for model, spec in benchmark.freeze["model_limit_evidence"]["models"].items():
        values, source = pinned_model(args.model_root, model, spec)
        models[model] = {
            "sources": source, **certify(benchmark, model, values),
            "historical_runtime_parity": historical_parity(model, values, spec["digest"]),
        }
        values_by_model[model] = values
    shared = max(model["request_plus_reserve_upper_bound"] for model in models.values())
    cap = shared + ALLOWANCE
    for name, result in models.items():
        result["memory"] = memory(values_by_model[name], result["sources"]["weight_size_bytes"],
                                  cap, args.gpu_free_mib)
    print(json.dumps({
        "schema_version": 1, "amendment": "repository-navigation-v1-context-amendment-1",
        "status": "proposed_offline_only",
        "parent_freeze_sha256": digest((ROOT / "evals/fixtures/repository_navigation_v1/freeze.json").read_bytes()),
        "old_vector_plus_reserve_max": 5094, "offline_bound": shared,
        "runtime_parity_allowance": ALLOWANCE, "proposed_shared_context": cap,
        "models": models, "inference_authorized": False,
    }, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
