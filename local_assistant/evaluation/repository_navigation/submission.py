"""Recover complete file blocks and apply them to an isolated fixture copy."""

from pathlib import Path
import re
from tempfile import TemporaryDirectory
from contextlib import contextmanager

from .controller import digest, tree_hash

ALLOWED = {"cli.py", "service.py"}
PATH_LINE = re.compile(r"[^\s]+\.py")


def extract(response):
    # Markdown physical lines use LF or CRLF. Unicode string content must
    # never be treated as a line break while finding the enclosing fences.
    first, *remaining = response.split("\n")
    lines = [first]
    for line in remaining:
        lines[-1] += "\n"
        lines.append(line)
    files = {}
    placement = {}
    violations = []
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        index += 1
        if not line:
            continue
        if PATH_LINE.fullmatch(line) and index < len(lines) and lines[index].strip() == "```python":
            path, form = line, "preceding"
            index += 1
        elif line == "```python":
            if index == len(lines):
                raise ValueError("incomplete block")
            path, form = lines[index].strip(), "inside"
            index += 1
            violations.append("inside_fence_filename")
            if index < len(lines) and lines[index].strip() == "```python":
                violations.append("nested_opener")
                index += 1
        elif line.startswith("```"):
            raise ValueError("unexpected fence")
        else:
            violations.append("outside_content")
            continue
        if path not in ALLOWED or path in files:
            raise ValueError("unknown or duplicate output path")
        start = index
        while index < len(lines) and lines[index].strip() != "```":
            if lines[index].lstrip().startswith("```"):
                raise ValueError("ambiguous nested fence")
            index += 1
        if index == len(lines) or not "".join(lines[start:index]).strip():
            raise ValueError("incomplete or empty block")
        files[path] = "".join(lines[start:index]).encode()
        placement[path] = form
        index += 1
    if not files:
        raise ValueError("no recoverable files")
    return {
        "files": files, "placement": placement, "violations": sorted(set(violations)),
        "input_sha256": digest(response.encode()), "code_hashes": {p: digest(b) for p, b in files.items()},
        "missing_files": sorted(ALLOWED - files.keys()), "semantic_repair_applied": False,
    }


@contextmanager
def applied_workspace(benchmark, extracted):
    if tree_hash(benchmark.fixture) != benchmark.freeze["fixture_tree_sha256"]:
        raise ValueError("fixture changed before application")
    files = extracted["files"]
    if not files.keys() <= ALLOWED or {p: digest(b) for p, b in files.items()} != extracted["code_hashes"]:
        raise ValueError("invalid extracted inventory or digest")
    changed = sorted(p for p in files if files[p] != benchmark.fixture[p])
    unchanged = sorted(files.keys() - set(changed))
    contents = {**benchmark.fixture, **files}
    with TemporaryDirectory(prefix="task-tracker-candidate-") as directory:
        root = Path(directory)
        for path, content in contents.items():
            (root / path).write_bytes(content)
        yield root, {
            "changed": changed, "unchanged": unchanged, "missing": extracted["missing_files"],
            "format_compliant": not unchanged and not extracted["violations"],
            "hashes": {path: digest(content) for path, content in contents.items()},
        }
