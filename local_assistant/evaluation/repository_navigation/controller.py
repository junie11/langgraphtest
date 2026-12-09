"""Frozen task access, message assembly, and scripted navigation."""

from dataclasses import dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
import stat

from langchain_core.messages import AIMessage, HumanMessage
from ...core.models import IncompleteResultError, InferenceError, num_predict_for
from ...core.routing import LocalSpecialistResponder, specialist_system_prompt
from ..config import candidate_config


V1_BASE = "evals/fixtures/repository_navigation_v1"
V1_FREEZE_SHA256 = "6798a6e3da9a4792e4dc58199166e9d3d447f39877e83dca9b96e7478b2bac2a"
V2_FREEZE_PATH = "evals/fixtures/repository_navigation_v2/freeze.json"
V2_FREEZE_SHA256 = "4e5c934edf225b4b21d97c8e664be496746d06b0228d514240165f264f2b52d2"


def digest(data):
    return sha256(data).hexdigest()


def wire(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def message(role, content):
    return {"role": role, "content": content}


def read_verified(path, expected):
    data = path.read_bytes()
    if digest(data) != expected:
        raise ValueError("frozen input hash mismatch")
    return data


def tree_hash(data):
    return digest("".join(f"{name}\0{digest(data[name])}\n" for name in sorted(data)).encode())


def snapshot_tree(root, entries, expected):
    if root.is_symlink() or not root.is_dir():
        raise ValueError("invalid fixture root")
    names = [entry["path"] for entry in entries]
    if names != sorted(set(names)) or sorted(p.name for p in root.iterdir()) != names:
        raise ValueError("fixture inventory mismatch")
    data = {}
    for entry in entries:
        name = entry["path"]
        if Path(name).name != name or name in (".", ".."):
            raise ValueError("invalid fixture filename")
        path = root / name
        if not stat.S_ISREG(path.lstat().st_mode):
            raise ValueError("fixture entry is not a regular file")
        content = read_verified(path, entry["sha256"])
        if len(content) != entry["bytes"]:
            raise ValueError("fixture size mismatch")
        content.decode("utf-8")
        data[name] = content
    if tree_hash(data) != expected:
        raise ValueError("fixture tree hash mismatch")
    return data


@dataclass
class Benchmark:
    freeze: dict
    case: dict
    fixture: dict
    navigation_system: str
    implementation_system: str
    token_context: object = None
    version: int = 1

    @classmethod
    def load(cls, repo, version=1):
        parent_path = f"{V1_BASE}/freeze.json"
        case_path = "evals/cases/repository_navigation_v1.json"
        manifest_path = f"{V1_BASE}/manifest.json"
        fixture_root = f"{V1_BASE}/task_tracker"
        if version == 1:
            freeze = json.loads(read_verified(repo / parent_path, V1_FREEZE_SHA256))
        elif version == 2:
            freeze = json.loads(read_verified(repo / V2_FREEZE_PATH, V2_FREEZE_SHA256))
            if (freeze["parent_freeze_path"], freeze["parent_freeze_sha256"]) != (
                parent_path, V1_FREEZE_SHA256
            ):
                raise ValueError("invalid version 2 parent freeze")
            read_verified(repo / parent_path, V1_FREEZE_SHA256)
            case_path = freeze["case_path"]
            manifest_path = freeze["manifest_path"]
            fixture_root = freeze["fixture_root"]
        else:
            raise ValueError(f"unknown repository-navigation contract version: {version}")
        case = json.loads(read_verified(repo / case_path, freeze["case_sha256"]))
        manifest = json.loads(read_verified(repo / manifest_path, freeze["manifest_sha256"]))
        review = read_verified(
            repo / freeze["review_contract_path"], freeze["review_contract_sha256"]
        ).decode()
        read_verified(repo / freeze["context_contract_path"], freeze["context_contract_sha256"])
        navigation = review.split("```text\n", 1)[1].split("\n```", 1)[0]
        implementation = specialist_system_prompt("coding", "implementation")
        for content, key in (
            (navigation, "navigation_system_sha256"),
            (implementation, "implementation_system_sha256"),
            (case["prompt"]["request"], "request_sha256"),
        ):
            if digest(content.encode()) != freeze[key]:
                raise ValueError("frozen prompt hash mismatch")
        fixture = snapshot_tree(repo / fixture_root, manifest["files"], freeze["fixture_tree_sha256"])
        return cls(freeze, case, fixture, navigation, implementation, version=version)

    def shared(self, text):
        return text + "\n\n=== README.md ===\n" + self.fixture["README.md"].decode()

    def initial(self):
        examples = "\n".join(map(wire, self.case["navigation"]["operations"]))
        return [
            message("system", self.navigation_system),
            message("user", self.shared(self.case["prompt"]["feature_request"])
                    + "\n=== Navigation operation examples ===\n" + examples),
        ]

    def final(self, condition, navigation=None):
        if condition == "A":
            reads = dict.fromkeys(self.case["conditions"]["A"]["files"])
        elif condition == "B" and navigation is not None:
            if navigation["status"] not in ("finished", "budget_exhausted", "context_limit"):
                raise ValueError("navigation cannot supply implementation context")
            reads = {}
            for item in navigation["ledger"]:
                result = item.get("result", {})
                if result.get("ok") and result.get("action") == "read_file":
                    reads.setdefault(result["path"], item["decision"])
        else:
            raise ValueError("expected A or completed B")
        request = self.case["prompt"]["request"]
        if self.version == 2:
            prompt = request + "\n" + self.implementation_file("README.md", self.fixture["README.md"])
        else:
            prompt = self.shared(request)
        provenance = []
        for path, decision in sorted(reads.items()):
            data = self.fixture[path]
            prompt += self.implementation_file(path, data)
            provenance.append({
                "path": path, "decision": decision, "source": "curated" if condition == "A" else "read_file",
                "bytes": len(data), "sha256": digest(data),
            })
        return [message("system", self.implementation_system), message("user", prompt)], provenance

    def implementation_file(self, path, data):
        if self.version == 1:
            return f"\n=== {path} ===\n" + data.decode()
        if not data.endswith(b"\n"):
            raise ValueError(f"presented file lacks a trailing newline: {path}")
        presentation = self.freeze["source_presentation"]
        return presentation["open"].format(path=path) + data.decode() + presentation["close"]

    @property
    def freeze_sha256(self):
        return V2_FREEZE_SHA256 if self.version == 2 else V1_FREEZE_SHA256

    @property
    def context_cap(self):
        if self.token_context is not None:
            return self.token_context.cap
        return self.freeze["context"]["shared_num_ctx"]

    def preflight(self, messages, *, navigation=False):
        settings = self.freeze["context"]
        reserve = settings["navigation_output_reserve" if navigation else "implementation_output_reserve"]
        if self.token_context is not None:
            return self.token_context.preflight(messages, reserve)
        body = wire(messages).encode()
        overhead = settings["fixed_template_and_safety_allowance"] + (
            len(messages) * settings["template_allowance_per_message"]
        )
        cap = self.context_cap
        needed = len(body) + overhead + reserve
        return {
            "bytes": len(body), "overhead": overhead, "reserved": reserve, "required": needed,
            "cap": cap, "status": "ready" if needed <= cap else "blocked", "sha256": digest(body),
        }


FIELDS = {"list_files": {"action"}, "finish": {"action"},
          "read_file": {"action", "path"}, "search_code": {"action", "query"}}
ERRORS = {
    "invalid_action": "Invalid action.",
    "invalid_query": "Invalid query.",
    "disallowed_path": "Path is not allowed.",
    "file_too_large": "File exceeds limit.",
    "truncated": "Response was truncated.",
}


def error(code, action=None):
    return {"ok": False, "action": action, "error": {"code": code, "message": ERRORS[code]}}


def unique_object(pairs):
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("duplicate JSON key")
    return value


def parse(raw):
    try:
        action = json.loads(raw, object_pairs_hook=unique_object)
        if isinstance(action, dict) and set(action) == FIELDS.get(action.get("action")):
            return action
    except (ValueError, TypeError, RecursionError):
        pass
    return None


def search(files, query):
    rows = []
    for path in sorted(files):
        if path.endswith(".py"):
            for number, line in enumerate(files[path].decode().splitlines(), 1):
                if query in line:
                    rows.append({"path": path, "line": number, "text": line})
    for count in range(min(20, len(rows)), -1, -1):
        limited = count < len(rows)
        reason = (
            "both" if len(rows) > 20 and count < 20 else
            "match_cap" if len(rows) > 20 else "byte_cap"
        ) if limited else None
        result = dict(ok=True, action="search_code", matches=rows[:count],
                      limited=limited, limit_reason=reason)
        if len(wire(result).encode()) <= 4096:
            return result
    raise AssertionError("empty search envelope exceeds bound")


def act(files, action):
    name = action["action"]
    result = {"ok": True, "action": name}
    if name == "list_files":
        return {**result, "paths": sorted(files)}
    if name == "read_file":
        path = action["path"]
        if not isinstance(path, str) or not path.endswith(".py") or path not in files:
            return error("disallowed_path", name)
        if len(files[path]) > 8192:
            return error("file_too_large", name)
        return {**result, "path": path, "content": files[path].decode()}
    if name == "search_code":
        query = action["query"]
        if not isinstance(query, str) or not 1 <= len(query) <= 80 or not query.strip():
            return error("invalid_query", name)
        try:
            query.encode()
        except UnicodeEncodeError:
            return error("invalid_query", name)
        return search(files, query)
    return result


@dataclass(frozen=True)
class Reply:
    content: str
    truncated: bool = False


def navigate(benchmark, scripted):
    """Consume script entries only. No external generation backend is present."""
    script = iter(scripted)
    return run_navigation(benchmark, lambda _messages: next(script))


def run_navigation(benchmark, generate):
    """Run bounded navigation with an explicitly supplied transport."""
    messages = benchmark.initial()
    ledger = []
    status = "budget_exhausted"
    blocked_preflight = None
    for decision in range(1, benchmark.case["navigation"]["max_decisions"] + 1):
        try:
            preflight = benchmark.preflight(messages, navigation=True)
        except Exception as exc:
            # No call was sent. Keep the decisions already made.
            ledger.append({"decision": decision, "preflight": None, "stage": "preflight",
                           "error": type(exc).__name__})
            status = "infrastructure_incomplete"
            break
        if preflight["status"] == "blocked":
            status = "context_limit"
            blocked_preflight = preflight
            break
        try:
            reply = generate(messages.copy())
            if isinstance(reply, Exception):
                raise reply
            action = None if reply.truncated else parse(reply.content)
            result = act(benchmark.fixture, action) if action else error(
                "truncated" if reply.truncated else "invalid_action"
            )
        except Exception as exc:
            entry = {"decision": decision, "preflight": preflight, "error": type(exc).__name__}
            if getattr(exc, "call_sent", True) is False:
                entry["stage"] = "preflight"  # stopped before a request; not a decision
            if hasattr(exc, "call_stage"):
                entry["cause"] = exc.call_stage
            ledger.append(entry)
            status = "infrastructure_incomplete"
            break
        ledger.append({
            "decision": decision, "preflight": preflight, "action": action,
            "raw_sha256": digest(reply.content.encode(errors="surrogatepass")), "raw_response": reply.content,
            "result": result,
        })
        try:
            messages.extend([
                message("assistant", wire(action if result["ok"] else {"action": "invalid"})),
                message("user", wire(result)),
            ])
        except Exception as exc:  # keep the ledger rather than lose the decisions already made
            ledger[-1]["stage"] = "transcript"
            ledger[-1]["error"] = type(exc).__name__
            status = "infrastructure_incomplete"
            break
        if result == {"ok": True, "action": "finish"}:
            status = "finished"
            break
    return {
        "status": status, "ledger": ledger, "messages": messages,
        "decisions": sum(item.get("stage") != "preflight" for item in ledger),
        "blocked_preflight": blocked_preflight,
    }


def scripted_implementation(benchmark, condition, config, reply, navigation=None):
    """Record real responder assembly using an in-memory message recorder."""
    if condition == "B" and (navigation is None or navigation["status"] == "infrastructure_incomplete"):
        return {"status": "blocked", "reason": "navigation_incomplete", "behavior": "ungraded"}
    expected, sources = benchmark.final(condition, navigation)
    gate = benchmark.preflight(expected)
    common = {"preflight": gate, "sources": sources, "behavior": "ungraded"}
    if (
        gate["status"] == "blocked"
        or config["execution"].get("num_ctx") != gate["cap"]
        or num_predict_for(config, "coding") != gate["reserved"]
    ):
        return {**common, "status": "blocked", "reason": "context_preflight"}
    captured = []

    class Recorder:
        def invoke(self, messages):
            captured.extend(message(m.type if m.type != "human" else "user", m.content) for m in messages)
            if isinstance(reply, Exception):
                raise reply
            return AIMessage(content=reply.content, response_metadata={
                "done_reason": "length" if reply.truncated else "stop",
            })

    runtime = LocalSpecialistResponder(config, model_builder=lambda *_args, **_kw: Recorder(),
                                       response_mode="implementation")
    try:
        result = runtime.respond("coding", [HumanMessage(content=expected[1]["content"])])
    except IncompleteResultError as exc:
        result = exc.partial_reply
    except InferenceError:
        return {**common, "status": "infrastructure_incomplete", "messages": captured}
    if captured != expected:
        raise ValueError("assembled message sequence differs from preflight")
    return {**common, "status": "truncated" if result.response_metadata.get("truncated") else "completed",
            "messages": captured, "response": result.content}


def scripted_matrix(benchmark, base_config, scripts, replies, amendment=None):
    """Record the fixed two-model, two-arm experiment using synthetic inputs only.

    amendment selects the approved per-model token policy. Without it the
    parent byte policy applies, for historical reproduction.
    """
    models = benchmark.freeze["model_limit_evidence"]["models"]
    expected_arms = {(model, condition) for model in models for condition in ("A", "B")}
    if set(scripts) != set(models) or set(replies) != expected_arms:
        raise ValueError("script inventory differs from the frozen experiment")
    arms = {}
    for model in models:
        current = benchmark
        if amendment is not None:
            current = replace(benchmark, token_context=amendment.for_model(model, models[model]))
        config = candidate_config(base_config, model, "coding")
        config["execution"]["num_ctx"] = current.context_cap
        for condition in ("A", "B"):
            navigation = navigate(current, scripts[model]) if condition == "B" else None
            arms[(model, condition)] = {
                "navigation": navigation or {"status": "not_applicable", "decisions": 0},
                "implementation": scripted_implementation(
                    current, condition, config, replies[(model, condition)], navigation,
                ),
            }
    return arms
