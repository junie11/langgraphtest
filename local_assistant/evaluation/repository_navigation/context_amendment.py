"""Approved, additive token preflight policy for repository navigation v1."""

from dataclasses import dataclass
import json
from pathlib import Path

from .controller import digest, read_verified, wire
from .offline import pinned_model, render, token_count

APPROVAL_SHA256 = "454f213539a3e60c8d4e7f565280e36e62ecea59f52d071eed85d62e2acb75c2"
PROPOSAL_SHA256 = "29fff7c9ff5b43cfdfe6269822b215eec230acd9cd139ff959ec033af1df716f"
PARENT_SHA256 = "6798a6e3da9a4792e4dc58199166e9d3d447f39877e83dca9b96e7478b2bac2a"


@dataclass(frozen=True)
class ContextAmendment:
    record: dict
    model_root: Path
    approval_sha256: str = APPROVAL_SHA256

    @classmethod
    def load(cls, repo, model_root, approval_sha256=APPROVAL_SHA256):
        base = repo / "evals/fixtures/repository_navigation_v1"
        approval = json.loads(read_verified(base / "context_amendment_1.approved.json", approval_sha256))
        proposal = json.loads(read_verified(base / "context_amendment_1.proposal.json", PROPOSAL_SHA256))
        read_verified(base / "freeze.json", PARENT_SHA256)
        if (approval["approved_proposal_sha256"] != PROPOSAL_SHA256
                or approval["parent_freeze_sha256"] != PARENT_SHA256
                or approval["shared_num_ctx"] != proposal["proposed_context"]["shared_num_ctx"]):
            raise ValueError("amendment approval does not match the proposal")
        return cls(approval, model_root, approval_sha256)

    @property
    def cap(self):
        return self.record["shared_num_ctx"]

    def for_model(self, model, expected):
        metadata, identity = pinned_model(self.model_root, model, expected)
        if metadata[f"{metadata['general.architecture']}.context_length"] < self.cap:
            raise ValueError("model context limit is below approved cap")
        return TokenContext(self.record, model, metadata, identity)


def governing_approval(benchmark, amendment):
    if benchmark.version == 1:
        return APPROVAL_SHA256 if amendment is not None else None
    if amendment is None:
        raise ValueError("contract version 2 requires context amendment 1")
    approval = benchmark.freeze["context_amendment_approval_sha256"]
    if getattr(amendment, "approval_sha256", None) != approval:
        raise ValueError("context amendment approval does not match the contract version 2 freeze")
    return approval


@dataclass(frozen=True)
class TokenContext:
    record: dict
    model: str
    metadata: dict
    identity: dict

    @property
    def cap(self):
        return self.record["shared_num_ctx"]

    def preflight(self, messages, reserve):
        rendered = render(self.model, messages)
        tokens = token_count(self.metadata, rendered)
        overhead = self.record["runtime_parity_allowance"]
        required = tokens + overhead + reserve
        return {
            "policy": self.record["id"], "model": self.model,
            "offline_prompt_tokens": tokens, "overhead": overhead,
            "reserved": reserve, "required": required, "cap": self.cap,
            "status": "ready" if required <= self.cap else "blocked",
            "sha256": digest(wire(messages).encode()),
            "rendered_sha256": digest(rendered.encode()),
        }
