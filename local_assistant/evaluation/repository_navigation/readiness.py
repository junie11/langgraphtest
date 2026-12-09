"""Offline accounting and fake-transport evidence. No model endpoint is used."""

import argparse
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
import re
from unittest.mock import patch

import httpx
from langchain_ollama import ChatOllama

from ...core.models import build_chat_model
from .context_amendment import PROPOSAL_SHA256, ContextAmendment, governing_approval
from .controller import Benchmark, Reply, digest, navigate, wire
from .experiment import FREEZE, ROOT, as_messages, frozen_config, observed_context
from .offline import pinned_model, render, token_count


def fake_transport(config, model, reserve, messages, num_ctx):
    observations = []

    def handler(request):
        body = json.loads(request.content)
        if request.method != "POST" or request.url.path != "/api/chat" or observations:
            raise AssertionError("unexpected request or retry")
        observations.append(body)
        return httpx.Response(200, json={
            "model": model, "done": True, "done_reason": "stop",
            "message": {"role": "assistant", "content": "recorded"},
        })

    def factory(**kwargs):
        return ChatOllama(**kwargs, sync_client_kwargs={"transport": httpx.MockTransport(handler)})

    with patch("local_assistant.core.models.ChatOllama", factory):
        client = build_chat_model(config, model, installed={model: "fake-transport-only"},
                                  metadata={}, num_predict=reserve)
        client.invoke(as_messages(messages))
    request, = observations
    options = request["options"]
    # The caller states the contract value; the configuration cannot vouch for itself.
    assert config["execution"]["num_ctx"] == num_ctx
    assert options["num_ctx"] == num_ctx and options["num_predict"] == reserve
    assert options["temperature"] == 0 and request["think"] is False
    assert request["model"] == model and not request.get("tools")
    assert [{k: m[k] for k in ("role", "content")} for m in request["messages"]] == messages
    return {"num_ctx": options["num_ctx"], "num_predict": reserve, "temperature": options["temperature"],
            "think": request["think"], "model": model, "tools": 0, "method": "HTTPX MockTransport",
            "requests": len(observations), "keep_alive": request.get("keep_alive")}


def vectors(benchmark):
    finish = Reply('{"action":"finish"}')
    worst = Reply(wire(benchmark.freeze["context"]["largest_navigation_exchange_witness"]))
    maximum = navigate(benchmark, [worst] * 7 + [finish])
    reads = [Reply(wire({"action": "read_file", "path": p}))
             for p in benchmark.fixture if p.endswith(".py")]
    return {
        "initial_navigation": benchmark.initial(),
        "eighth_navigation": maximum["messages"][:-2],
        "A_implementation": benchmark.final("A")[0],
        "B_implementation": benchmark.final("B", navigate(benchmark, reads + [finish]))[0],
    }


def memory(values, weight, cap, free):
    arch = values["general.architecture"]
    field = lambda name: values[f"{arch}.{name}"]
    head_dim = field("embedding_length") // field("attention.head_count")
    key_dim = values.get(f"{arch}.attention.key_length", head_dim)
    value_dim = values.get(f"{arch}.attention.value_length", head_dim)
    heads = field("attention.head_count_kv")
    layers = field("block_count")
    kv = cap * layers * heads * (key_dim + value_dim) * 2
    weight_mib = weight / 2**20
    kv_mib = kv / 2**20
    # Diagnostic allowances only; no claim that these bound the live allocator.
    working_mib, free_margin_mib = 768, 512
    estimate = weight_mib + kv_mib + working_mib + free_margin_mib
    return {
        "layers": layers, "kv_heads": heads, "key_dim": key_dim, "value_dim": value_dim,
        "KV_dtype_assumption": "FP16 K and V", "sequences": 1, "weight_mib": weight_mib,
        "kv_mib": kv_mib, "weights_plus_kv_mib": weight_mib + kv_mib,
        "working_allowance_mib": working_mib, "free_margin_mib": free_margin_mib,
        "estimated_required_free_mib": estimate, "available_free_mib": free,
        "within_estimate": free is not None and estimate <= free,
        "runtime_feasibility_verified": False,
    }


def runner_log(path, runtime_version):
    """Check that the designated log can evidence a scored call.

    Only the fixed runtime fields below are extracted. Earlier load records
    show the format the scored-run parser must read. No model is loaded.
    """
    report = {"path_sha256": digest(str(path.resolve()).encode()), "runtime_version": runtime_version,
              "ready": False, "basis": "fields written by earlier loads recorded in this log"}
    try:
        text = path.read_bytes().decode("utf-8", "replace")
        last_context = observed_context(path, 0, 1)
    except (OSError, RuntimeError) as exc:
        return {**report, "reason": type(exc).__name__}
    versions = re.findall(r"\(version (\d+\.\d+\.\d+)\)", text)
    parallel = re.findall(r"\bOLLAMA_NUM_PARALLEL:(\d+)", text)
    report.update(
        logged_version=versions[-1] if versions else None,
        num_parallel=int(parallel[-1]) if parallel else None,
        sequence_records=len(re.findall(r"\bn_seq_max\s*[=:]\s*\d+", text)),
        context_fields=sorted(set(re.findall(r"\b(n_ctx_(?:per_seq|seq))\s*[=:]", text))),
        last_logged_context=last_context,
    )
    report["ready"] = (
        runtime_version is not None and report["logged_version"] == runtime_version
        and report["num_parallel"] == 1
    )
    return report


def audit(model_root, gpu_free_mib, gpu_total_mib, amendment=None, log_path=None,
          runtime_version=None, loaded_models=None, version=1):
    """Parent byte-policy audit, or the approved token-policy audit with ``amendment``."""
    benchmark = Benchmark.load(ROOT, version)
    approval = governing_approval(benchmark, amendment)
    base_config = json.loads((ROOT / "config/model_roles.example.yaml").read_bytes())
    result = {
        "status": "no_go", "freeze_sha256": benchmark.freeze_sha256,
        "model_digests": {}, "models": {}, "gates": {},
        "gpu": {"free_mib": gpu_free_mib, "total_mib": gpu_total_mib},
        "generation_calls": 0, "models_loaded": 0,
    }
    if benchmark.version == 2:
        result["contract_version"] = 2
    proposal = None
    if amendment is not None:
        proposal = json.loads(
            (FREEZE.parent / "context_amendment_1.proposal.json").read_bytes()
        )["proposed_context"]
    for name, spec in benchmark.freeze["model_limit_evidence"]["models"].items():
        values, source = pinned_model(model_root, name, spec)
        current = benchmark
        if amendment is not None:
            current = replace(benchmark, token_context=amendment.for_model(name, spec))
        conf = frozen_config(base_config, current, name)
        result["model_digests"][name] = source["manifest_sha256"]
        rows = {}
        for label, messages in vectors(benchmark).items():
            nav = label.endswith("_navigation")
            preflight = benchmark.preflight(messages, navigation=nav)
            frozen = benchmark.freeze["context"]["maximums"][label]
            assert preflight["sha256"] == frozen["sha256"]
            rendered = render(name, messages)
            rendered_bytes = rendered.encode()
            tokens = token_count(values, rendered)
            if amendment is not None:
                gate = current.preflight(messages, navigation=nav)
                assert gate["status"] == "ready" and gate["cap"] == amendment.cap
                assert gate["offline_prompt_tokens"] == tokens and gate["sha256"] == frozen["sha256"]
                rows[label] = {
                    "message_sha256": gate["sha256"], "rendered_bytes": len(rendered_bytes),
                    "rendered_sha256": gate["rendered_sha256"], "offline_prompt_tokens": tokens,
                    "reserved": gate["reserved"], "runtime_parity_allowance": gate["overhead"],
                    "required": gate["required"], "cap": gate["cap"],
                    "remaining": gate["cap"] - gate["required"],
                    "wire": fake_transport(conf, name, gate["reserved"], messages, amendment.cap),
                }
                continue
            assert len(rendered_bytes) <= preflight["bytes"] + preflight["overhead"]
            assert tokens + preflight["reserved"] <= preflight["cap"]
            rows[label] = {
                "serialized_bytes": preflight["bytes"], "allowance": preflight["overhead"],
                "rendered_bytes": len(rendered_bytes), "rendered_sha256": sha256(rendered_bytes).hexdigest(),
                "offline_prompt_tokens": tokens, "reserved": preflight["reserved"],
                "remaining_after_reserve": preflight["cap"] - tokens - preflight["reserved"],
                "wire": fake_transport(conf, name, preflight["reserved"], messages,
                                       benchmark.freeze["context"]["shared_num_ctx"]),
            }
        if amendment is not None:
            # The largest vector must reproduce the bound the approval was granted on.
            bound = max(row["offline_prompt_tokens"] + row["reserved"] for row in rows.values())
            assert bound == proposal[re.sub(r"[^a-z0-9]", "_", name) + "_request_plus_reserve_upper_bound"]
        result["models"][name] = {
            **source, "context_limit": values[f"{values['general.architecture']}.context_length"],
            "requests": rows,
            "memory": memory(values, source["weight_size_bytes"], conf["execution"]["num_ctx"], gpu_free_mib),
        }
    fits = all(model["memory"]["within_estimate"] for model in result["models"].values())
    if amendment is None:
        result["gates"] = {"template": True, "fake_transport": True, "memory": fits, "runner_log": False}
        result["reason"] = "memory_estimate_and_runtime_log_preflight"
        return result
    log = runner_log(log_path, runtime_version) if log_path else {"ready": False, "reason": "not_supplied"}
    result.update(
        amendment_sha256=approval, amendment_proposal_sha256=PROPOSAL_SHA256,
        shared_num_ctx=amendment.cap, runner_log=log, runner_log_path_sha256=log.get("path_sha256"),
        runtime={"version": runtime_version, "loaded_models": loaded_models},
        inference_authorized=False,
    )
    # A free-memory reading only describes an idle runner.
    result["gates"] = {"template": True, "fake_transport": True,
                       "memory": fits and loaded_models == 0, "runner_log": log["ready"]}
    failed = sorted(name for name, passed in result["gates"].items() if not passed)
    result["status"] = "no_go" if failed else "go"
    result["reason"] = "failed_gates:" + ",".join(failed) if failed else None
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model-root", type=Path, required=True)
    parser.add_argument("--gpu-free-mib", type=int)
    parser.add_argument("--gpu-total-mib", type=int)
    parser.add_argument("--contract-version", type=int, choices=(1, 2), default=1)
    parser.add_argument("--context-amendment-1", action="store_true")
    parser.add_argument("--runner-log", type=Path)
    parser.add_argument("--ollama-version")
    parser.add_argument("--loaded-models", type=int)
    args = parser.parse_args()
    if args.contract_version == 2 and not args.context_amendment_1:
        parser.error("--contract-version 2 requires --context-amendment-1")
    amendment = None
    if args.contract_version == 2:
        benchmark = Benchmark.load(ROOT, 2)
        amendment = ContextAmendment.load(ROOT, args.model_root, benchmark.freeze["context_amendment_approval_sha256"])
    elif args.context_amendment_1:
        amendment = ContextAmendment.load(ROOT, args.model_root)
    print(json.dumps(audit(args.model_root, args.gpu_free_mib, args.gpu_total_mib, amendment,
                           args.runner_log, args.ollama_version, args.loaded_models, version=args.contract_version),
                     indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
