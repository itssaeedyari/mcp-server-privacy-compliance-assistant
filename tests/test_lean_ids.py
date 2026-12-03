# Copyright 2026 Saeed Yari
# SPDX-License-Identifier: Apache-2.0
"""Canonical IDs and the lean results: exact ID routing, ID format, limit and min_score bounds, and size."""

import asyncio
import json
import re

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from privacy_mcp import server
from privacy_mcp.registry import (
    MAX_MATCHES,
    RULES,
    canonical,
    get_registry,
    normalize_code,
)

REG = get_registry()
CANONICAL_ID = re.compile(r"PRIVACY:[A-Z]{2}(-[A-Z0-9]+)?(:[A-Z0-9_]+)?")
TOKEN_BUDGET_CHARS = 450  # about 120 tokens


def search(query: str, **kwargs) -> dict:
    return json.loads(server.search_privacy_rules(query, **kwargs))


def test_detail_adds_what_the_number_leaves_out():
    (lean,) = search("California breach notification deadline")["matches"]
    full = search("California breach notification deadline", detail=True)
    (match,) = full["matches"]
    record = REG.records["US-CA"]
    assert "note" not in lean and {k: match[k] for k in lean} == lean  # the same match, with more fields
    assert match["note"] == record["breach_notes"] and match["source_url"] == record["source_url"]
    assert match["last_verified"] == record["last_verified"] and "not legal advice" in full["disclaimer"]
    for rule in RULES:  # every rule can be read this way; CONSENT has no note of its own
        (match,) = search(f"PRIVACY:US-CA:{rule}", detail=True)["matches"]
        assert match["id"] == f"PRIVACY:US-CA:{rule}" and ("note" in match) == (rule != "CONSENT")


def ids(query: str, **kwargs) -> list[str]:
    return [m["id"] for m in search(query, **kwargs)["matches"]]


def every_id(value):
    """Each value under an 'id' key, at any depth."""
    if isinstance(value, dict):
        for k, v in value.items():
            if k == "id":
                yield v
            yield from every_id(v)
    elif isinstance(value, list):
        for v in value:
            yield from every_id(v)


# ---------------------------------------------------------------- exact ID routing

@pytest.mark.parametrize("query", ["PRIVACY:US-CA:BREACH_NOTIFY", "privacy:us-ca:breach_notify",
                                   "what does PRIVACY:US-CA:BREACH_NOTIFY say?"])
def test_an_exact_rule_id_answers_alone(query):
    assert search(query) == {"advisory_only": True, "matches": [
        {"id": "PRIVACY:US-CA:BREACH_NOTIFY", "title": "Breach notification deadline", "score": 1.0, "value": 30,
         "unit": "days"}], "total": 1}


@pytest.mark.parametrize("query, code", [
    ("GDPR", "EU"), ("gdpr", "EU"), ("CCPA", "US-CA"), ("CPRA", "US-CA"), ("LGPD", "BR"), ("PIPL", "CN"),
    ("DPDP", "IN"), ("US-CA", "US-CA"), ("us_ca", "US-CA"), ("CA-QC", "CA-QC"), ("AE-DIFC", "AE-DIFC"),
    ("EU-DE", "DE"), ("gb", "GB"), ("UK", "GB"), ("PRIVACY:BR", "BR"), ("California", "US-CA"),
    ("New York", "US-NY"), ("UK GDPR", "GB"),
])
def test_a_jurisdiction_alone_lists_its_rules_in_order(query, code):
    result = search(query)
    assert [m["id"] for m in result["matches"]] == [canonical(code, rule) for rule in list(RULES)[:3]]
    assert all(m["score"] == 1.0 for m in result["matches"]) and "fallback" not in result


@pytest.mark.parametrize("query, expected", [
    ("GDPR breach notification deadline", ["PRIVACY:EU:BREACH_NOTIFY"]),
    ("How long do we have to answer a DSAR in California?", ["PRIVACY:US-CA:DSAR"]),
    ("do we need consent for cookies in Germany?", ["PRIVACY:DE:CONSENT"]),
    ("LGPD children age", ["PRIVACY:BR:CHILDREN"]),
    ("must we honor GPC in US-CO", ["PRIVACY:US-CO:GPC"]),
    ("transfer data from Brazil", ["PRIVACY:BR:TRANSFER"]),
    ("GDPR vs CCPA breach", ["PRIVACY:EU:BREACH_NOTIFY", "PRIVACY:US-CA:BREACH_NOTIFY"]),
])
def test_a_jurisdiction_and_a_rule(query, expected):
    assert ids(query) == expected


def test_values_come_from_the_registry_record():
    for code in ("EU", "DE", "US-CA", "BR", "CN", "AE-DIFC"):
        record = REG.records[code]
        by_rule = {m["id"].rsplit(":", 1)[1]: m for m in search(code, limit=5)["matches"]}
        for rule, field in (("DSAR", "dsar_deadline"), ("BREACH_NOTIFY", "breach_deadline")):
            shown = {k: by_rule[rule].get(k) for k in ("value", "unit")}
            assert shown == (record[field] or {"value": None, "unit": None}), (code, rule)
        assert by_rule["CONSENT"]["value"] == record["consent_model"] and "unit" not in by_rule["CONSENT"]
        assert by_rule["CHILDREN"]["value"] == record["children_age_threshold"]
    assert search("GPC California")["matches"][0]["value"] is True
    assert "value" not in search("PRIVACY:FR:TRANSFER")["matches"][0]  # answered per destination by the transfer check


# ---------------------------------------------------------------- fallback and routing

def test_fallback_is_flagged():
    for query in ("MX", "PRIVACY:MX", "PRIVACY:MX:DSAR", "breach notification"):  # unmapped, or no jurisdiction
        result = search(query)
        assert result["fallback"] is True and all(m["id"].startswith("PRIVACY:EU:") for m in result["matches"])
    assert "fallback" not in search("EU breach notification")


def test_us_without_a_state_is_flagged():
    for query in ("US breach", "US", "usa DSAR", "PRIVACY:US:BREACH_NOTIFY", "GB and US breach"):
        result = search(query)
        assert result["needs_subnational_resolution"] is True and "fallback" not in result, query
        assert any(m["id"].startswith("PRIVACY:US-FEDERAL:") for m in result["matches"]), query
    for query in ("US-CA breach", "US-FEDERAL breach", "California", "GB breach", "MX breach"):
        assert "needs_subnational_resolution" not in search(query), query
    # a state or province without a record is answered with its country's, and says so
    wy, ab, on = search("US-WY breach"), search("CA-AB breach"), search("PRIVACY:CA-ON:DSAR")
    assert wy["resolved_via"] == "parent" and wy["matches"][0]["id"] == "PRIVACY:US-FEDERAL:BREACH_NOTIFY"
    assert ab["resolved_via"] == "parent" and ab["own_law_not_covered"] is True
    assert on["resolved_via"] == "parent" and on["matches"][0]["id"] == "PRIVACY:CA:DSAR"
    assert not {"own_law_not_covered", "needs_subnational_resolution", "fallback"} & (set(wy) | set(on))
    for query in ("US-CA breach", "CA-QC breach", "DE breach", "US breach", "MX breach"):
        assert "resolved_via" not in search(query) and "own_law_not_covered" not in search(query), query
    # the transfer rules are federal, so the verdict for a 'US' origin holds in every state: no flag, no state to ask for
    assert json.loads(server.evaluate_cross_border_transfer("US", "CN")) == {
        "advisory_only": True, "id": "PRIVACY:US-FEDERAL:TRANSFER", "to": "CN", "status": "restricted", "risk": "high"}
    full = json.loads(server.evaluate_cross_border_transfer("US", "CN", detail=True))
    assert "routing" not in full and full["origin"]["requested"] == "US" and full["origin"]["code"] == "US-FEDERAL"
    assert json.loads(server.evaluate_cross_border_transfer("MX", "CN", detail=True))["routing"]["fallback_applied"]
    assert json.loads(server.evaluate_cross_border_transfer("US-WY", "CN", detail=True))["routing"]["resolved_via"] == "parent"


def test_codes_route_as_in_the_other_tools():
    assert ids("US breach") == ["PRIVACY:US-FEDERAL:BREACH_NOTIFY"]      # no federal law: the federal baseline
    assert ids("US-WY breach") == ["PRIVACY:US-FEDERAL:BREACH_NOTIFY"]   # no record of its own: its country
    assert ids("in it for the breach") == ["PRIVACY:EU:BREACH_NOTIFY"]   # lower-case words are not codes
    assert ids("IN breach") == ["PRIVACY:IN:BREACH_NOTIFY"]


def test_nothing_to_match_is_an_empty_list():
    for query in ("", "   ", "what is the weather", "California fines"):
        assert search(query) == {"advisory_only": True, "matches": [], "total": 0}


# ---------------------------------------------------------------- limit and min_score bounds

def test_limit_is_clamped():
    assert len(ids("GDPR")) == 3
    assert len(ids("GDPR", limit=0)) == len(ids("GDPR", limit=-5)) == 1
    assert len(ids("GDPR", limit=99)) == search("GDPR")["total"] == len(RULES) == 7  # all of them, when asked
    assert ids("GDPR", limit=2) == ids("GDPR", limit=99)[:2]
    many = "GB DE FR IT ES NL SE PL"  # eight jurisdictions and no rule named: 7 rules each
    assert len(ids(many, limit=99)) == MAX_MATCHES == 50 < search(many)["total"] == 56  # never more than 50


def test_min_score_bounds():
    query = "Quebec age of consent for children"  # CHILDREN covers 2 of the 3 words, CONSENT 1 of 3
    assert [(m["id"], m["score"]) for m in REG.search(query)["matches"]] == [("PRIVACY:CA-QC:CHILDREN", 0.667)]
    low = REG.search(query, min_score=0.0)["matches"]
    assert [m["id"] for m in low] == ["PRIVACY:CA-QC:CHILDREN", "PRIVACY:CA-QC:CONSENT"]  # a zero score never matches
    assert REG.search(query, min_score=0.7)["matches"] == []
    assert REG.search("GDPR breach", min_score=1.0)["matches"][0]["score"] == 1.0
    assert all(0.45 <= m["score"] <= 1.0 for q in ("GDPR", "IT security breach", query) for m in search(q)["matches"])


def test_search_is_cached_and_deterministic():
    REG.search.cache_clear()
    first = server.search_privacy_rules("GDPR breach notification deadline")
    assert server.search_privacy_rules("GDPR breach notification deadline") == first
    assert REG.search.cache_info().hits == 1 and REG.search.cache_info().maxsize == 512


# ---------------------------------------------------------------- canonical IDs everywhere

def test_every_code_parameter_takes_a_canonical_id():
    assert normalize_code("PRIVACY:US-CA:BREACH_NOTIFY") == normalize_code("privacy:us-ca") == "US-CA"
    assert server.get_jurisdiction_compliance("PRIVACY:US-CA:DSAR")["jurisdiction"]["id"] == "PRIVACY:US-CA"
    assert server.get_jurisdiction_compliance("LGPD")["jurisdiction"]["code"] == "BR"
    assert server.get_consent_requirements("PRIVACY:DE", "analytics")["jurisdiction"]["id"] == "PRIVACY:DE"
    lean = json.loads(server.evaluate_cross_border_transfer("PRIVACY:FR:TRANSFER", "PRIVACY:US"))
    assert lean == {"advisory_only": True, "id": "PRIVACY:FR:TRANSFER", "to": "US", "status": "conditional",
                    "risk": "low"}
    assert set(server.compare_jurisdictions(["PRIVACY:GB", "GDPR"])["jurisdictions"]) == {"GB", "EU"}


def test_every_id_in_every_result_is_canonical_and_in_the_registry():
    results = [
        search("GDPR", limit=5), search("breach notification"), search("GDPR vs CCPA breach"),
        server.get_jurisdiction_compliance("GB"), server.get_jurisdiction_compliance("US"),
        server.get_jurisdiction_compliance("MX"), server.get_consent_requirements("US-CA", "advertising"),
        server.compare_jurisdictions(["GB", "US", "MX"]),
        json.loads(server.evaluate_cross_border_transfer("GB", "US")),
        json.loads(server.evaluate_cross_border_transfer("MX", "US-CA", detail=True)),
        json.loads(next(iter(asyncio.run(server.mcp.read_resource("privacy://registry/frameworks")))).content),
    ]
    found = [i for r in results for i in every_id(r)]
    found += server.get_jurisdiction_compliance("US")["options"]
    found += [row["jurisdiction"] for row in server.compare_jurisdictions(["GB", "US", "MX"])["jurisdictions"].values()]
    assert len(found) > 100
    for i in found:
        assert CANONICAL_ID.fullmatch(i), i
        _, code, *rule = i.split(":")
        assert code in REG.records and (not rule or rule[0] in RULES), i


def test_transfer_fallback_is_flagged():
    lean = json.loads(server.evaluate_cross_border_transfer("MX", "US"))
    assert lean["id"] == "PRIVACY:EU:TRANSFER" and lean["fallback"] is True


def test_transfer_from_a_province_with_its_own_law_is_flagged():
    for origin in ("CA-AB", "CA-BC", "PRIVACY:CA-AB"):
        lean = json.loads(server.evaluate_cross_border_transfer(origin, "US"))
        assert lean["id"] == "PRIVACY:CA:TRANSFER" and lean["own_law_not_covered"] is True and "fallback" not in lean
    # the country's law is the one that applies: nothing to flag
    for origin in ("CA", "CA-ON", "CA-QC", "US-WY", "US", "DE-BY"):
        lean = json.loads(server.evaluate_cross_border_transfer(origin, "CN"))
        assert set(lean) == {"advisory_only", "id", "to", "status", "risk"}, origin


def test_unknown_codes_are_refused_not_guessed():
    for bad in ("PRIVACY:", "PRIVACY:CALIFORNIA", "PCI-DSS-4.0.1:8.3.6", "ASVS-5.0.0:V6.2.1"):
        with pytest.raises(ToolError, match="jurisdiction code"):
            server.get_jurisdiction_compliance(bad)


# ---------------------------------------------------------------- size and descriptions

def test_lean_results_fit_the_token_budget():
    queries = [*REG.records, "GDPR", "CCPA", "breach notification", "GDPR vs CCPA breach", "PRIVACY:US-FEDERAL"]
    for query in queries:
        text = server.search_privacy_rules(query)
        assert len(text) <= TOKEN_BUDGET_CHARS, (query, len(text))
        assert text == json.dumps(json.loads(text), separators=(",", ":"), ensure_ascii=False)  # compact
    longest = max(len(server.evaluate_cross_border_transfer(o, d)) for o in REG.records for d in ("US", "CN", "EU"))
    assert longest <= 120


def test_every_tool_description_ends_with_the_id_rule():
    tools = asyncio.run(server.mcp.list_tools())
    assert len(tools) == 5 and all(t.description.endswith(server.ID_NOTE) for t in tools)
    assert server.ID_NOTE.startswith("Returns exact canonical IDs") and "verbatim" in server.ID_NOTE
