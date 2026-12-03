# Copyright 2026 Saeed Yari
# SPDX-License-Identifier: Apache-2.0
"""Benchmark the lean tools against the three targets: canonical IDs only, at most 120 tokens for a 3-result
search, and a warm p95 under 15 ms.

    uv run python benchmark_mcp.py

Prints one JSON report per tool and exits 1 if the search tool misses a target.
"""

import json
import re
import statistics
import sys
import time
from collections.abc import Callable
from typing import Any

CANONICAL_ID_PATTERNS = [
    r"^PCI-DSS-4\.0\.1:(A\d+|\d+)(\.\d+)*$",
    r"^ASVS-5\.0\.0:V\d+(\.\d+)*$",
    r"^PRIVACY:[A-Z]{2}(-[A-Z0-9]+)?(:[A-Z0-9_]+)?$",
]


def estimate_tokens(text: str) -> int:
    return max(1, round(len(text) / 3.8))


def is_valid_canonical_id(id_str: str) -> bool:
    return any(re.match(pattern, id_str) for pattern in CANONICAL_ID_PATTERNS)


def run_benchmark(
    tool_fn: Callable[..., Any],
    queries: list[dict[str, Any]],
    iterations: int = 20,
    max_token_budget: int = 120,
    max_p95_ms: float = 15.0,
) -> dict[str, Any]:
    latencies_ms: list[float] = []
    token_counts: list[int] = []
    char_counts: list[int] = []
    invalid_ids: list[str] = []

    for q in queries:
        tool_fn(**q)

    for _ in range(iterations):
        for q in queries:
            start = time.perf_counter()
            raw_result = tool_fn(**q)
            latencies_ms.append((time.perf_counter() - start) * 1000)

            if isinstance(raw_result, (dict, list)):
                serialized = json.dumps(raw_result, separators=(",", ":"))
                parsed = raw_result
            else:
                serialized = str(raw_result)
                try:
                    parsed = json.loads(serialized)
                except json.JSONDecodeError:
                    parsed = {}

            char_counts.append(len(serialized))
            token_counts.append(estimate_tokens(serialized))

            items = []
            if isinstance(parsed, dict):
                # A single check (the transfer tool) is one item, not a list of matches.
                items = parsed.get("matches") or parsed.get("findings") or parsed.get("results") or [parsed]
            elif isinstance(parsed, list):
                items = parsed

            for item in items:
                if isinstance(item, dict) and "id" in item and not is_valid_canonical_id(str(item["id"])):
                    invalid_ids.append(str(item["id"]))

    latencies_ms.sort()
    p50_ms = statistics.median(latencies_ms)
    p95_ms = latencies_ms[min(len(latencies_ms) - 1, int(len(latencies_ms) * 0.95))]
    max_tokens = max(token_counts)

    return {
        "total_runs": len(latencies_ms),
        "latency_p50_ms": round(p50_ms, 3),
        "latency_p95_ms": round(p95_ms, 3),
        "avg_chars": round(statistics.mean(char_counts), 1),
        "avg_est_tokens": round(statistics.mean(token_counts), 1),
        "max_est_tokens": max_tokens,
        "id_integrity_passed": len(invalid_ids) == 0,
        "invalid_ids_sample": sorted(set(invalid_ids))[:5],
        "sla_passed": (p95_ms <= max_p95_ms) and (max_tokens <= max_token_budget) and (len(invalid_ids) == 0),
    }


SEARCH_QUERIES = ["GDPR", "CCPA", "US-CA", "LGPD", "AE-DIFC", "CA-QC", "PIPL", "DPDP", "DE", "MX",
                  "breach notification California", "GDPR breach notification deadline",
                  "How long do we have to answer a DSAR in Brazil?", "PRIVACY:US-CA:BREACH_NOTIFY"]
TRANSFERS = [("FR", "US"), ("GB", "US"), ("CN", "US"), ("US-CA", "CN"), ("BR", "DE"), ("FR", "IN")]


def main() -> int:
    from privacy_mcp import server

    report = {
        "search_privacy_rules": run_benchmark(server.search_privacy_rules, [{"query": q} for q in SEARCH_QUERIES]),
        "evaluate_cross_border_transfer": run_benchmark(
            server.evaluate_cross_border_transfer,
            [{"origin_code": o, "destination_code": d} for o, d in TRANSFERS]),
    }
    print(json.dumps(report, indent=2))
    return 0 if report["search_privacy_rules"]["sla_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
