import hashlib
import json
from typing import Any
from uuid import UUID


def compute_block_hash(payload: dict, parent_hash: str | None) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False) + (parent_hash or "")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def verify_block_chain(chain: list[Any]) -> dict:
    prev_hash = None
    for req in chain:
        expected = compute_block_hash(req.payload, prev_hash)
        if req.block_hash != expected:
            return {"valid": False, "chain_length": len(chain), "broken_at": req.uuid}
        prev_hash = req.block_hash
    return {"valid": True, "chain_length": len(chain), "broken_at": None}
