# Copyright 2026 Saeed Yari
# SPDX-License-Identifier: Apache-2.0
"""Guardrails shared by every tool: input caps and an opt-in, metadata-only audit log."""

import json
import os
import sys
from datetime import UTC, datetime

PARAM_LIMIT = 40  # codes, data categories, tracking types
PARAM_LIMITS = {"query": 200}
MAX_LIST = 30
AUDIT_ENV = "PRIVACY_MCP_AUDIT_LOG"


def check_params(arguments: dict) -> None:
    for name, value in arguments.items():
        items = value if isinstance(value, list) else [value]
        if isinstance(value, list) and len(value) > MAX_LIST:
            raise ValueError(f"{name} has {len(value)} items; the limit is {MAX_LIST}.")
        for v in items:
            limit = PARAM_LIMITS.get(name, PARAM_LIMIT)
            if isinstance(v, str) and len(v) > limit:
                raise ValueError(f"{name} is {len(v):,} characters; the limit is {limit}.")


def audit_log(**fields) -> None:
    """One JSON line on stderr per event when PRIVACY_MCP_AUDIT_LOG=1. Callers pass metadata only."""
    if os.environ.get(AUDIT_ENV) == "1":
        record = {"ts": datetime.now(UTC).isoformat(timespec="milliseconds"), **fields}
        print(json.dumps(record), file=sys.stderr, flush=True)
