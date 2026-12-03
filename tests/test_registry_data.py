# Copyright 2026 Saeed Yari
# SPDX-License-Identifier: Apache-2.0
"""The bundled registry is complete and well formed: every record has the fields the tools read, valid enums,
https sources and dates, and every code or group it references exists."""

import re
from datetime import date

import pytest

from privacy_mcp.registry import (
    CODE,
    CONSENT_STRICTNESS,
    RISKS,
    TRACKING_TYPES,
    UNIT_HOURS,
    country,
    get_registry,
)

REG = get_registry()
UPDATED = date.fromisoformat(REG.meta["last_updated"])
PHASE_1 = {"EU", *REG.groups["EU"], "GB", "CH", "US-CA", "US-FEDERAL", "CA", "CA-QC", "BR"}
PHASE_2 = {"CN", "IN", "JP", "KR", "SG", "AU", "ZA", "AE", "AE-DIFC", "AE-ADGM", "SA"}
PHASE_3 = {"US-VA", "US-CO", "US-CT", "US-UT", "US-TX", "US-OR", "US-MT", "US-IA", "US-DE", "US-NE", "US-NH",
           "US-NJ", "US-TN", "US-MN", "US-MD", "US-IN", "US-KY", "US-RI", "US-NY"}
IDENTITY = {"code", "name", "region", "phase", "status", "framework", "effective_date", "source_url", "sources",
            "last_verified", "regulator", "regulator_url"}
FIELDS = {  # field -> allowed types (None allowed where listed)
    **{f: str for f in ("framework", "regulator", "dsar_notes", "breach_notes", "sensitive_data_notes",
                         "children_notes", "max_penalty", "name")},
    "lawful_bases_required": bool,
    "dsar_deadline": (dict, type(None)),
    "breach_deadline": (dict, type(None)),
    "children_age_threshold": (int, type(None)),
    "dpo_mandatory_conditions": list,
    "mandatory_disclosures": list,
    "mandatory_ui_controls": list,
}
ENUMS = {"region": {"Europe", "North America", "LATAM", "APAC", "MEA"}, "phase": {1, 2, 3},
         "status": {"in_force", "enacted_not_yet_effective"}, "consent_model": {"opt-in", "opt-out", "notice"},
         "sensitive_data_consent": set(CONSENT_STRICTNESS)}
CODES = sorted(REG.records)


def valid_ref(ref: str) -> bool:
    return ref == "*" or (ref[1:] in REG.groups if ref.startswith("@") else bool(CODE.fullmatch(ref)))


def test_phases_are_covered():
    assert PHASE_1 | PHASE_2 | PHASE_3 <= set(REG.records), sorted((PHASE_1 | PHASE_2 | PHASE_3) - set(REG.records))
    assert len(REG.records) >= 60


def test_meta():
    assert re.fullmatch(r"\d+\.\d+\.\d+", REG.meta["schema_version"])
    assert REG.baseline in REG.records
    assert all(valid_ref(m) for members in REG.groups.values() for m in members)
    for name, profile in REG.meta["consent_profiles"].items():
        assert set(profile["tracking"]) == set(TRACKING_TYPES), name
        for t in profile["tracking"].values():
            assert isinstance(t["opt_in_required"], bool) and isinstance(t["opt_out_link_required"], bool)
            assert t["notes"]
        assert profile["banner_elements"]
    for code, f in REG.meta["fragmented"].items():
        assert f["federal"] in REG.records and code not in REG.records


@pytest.mark.parametrize("code", CODES)
def test_record(code):
    raw, r = REG.raw[code], REG.records[code]
    assert IDENTITY <= set(raw), f"{code}: missing {sorted(IDENTITY - set(raw))}"
    assert r["code"] == code and CODE.fullmatch(code)
    for field, types in FIELDS.items():
        assert isinstance(r.get(field), types), f"{code}.{field} = {r.get(field)!r}"
    for field, allowed in ENUMS.items():
        assert r[field] in allowed, f"{code}.{field} = {r[field]!r}"
    assert all(isinstance(x, str) and x for f in ("dpo_mandatory_conditions", "mandatory_disclosures",
                                                  "mandatory_ui_controls") for x in r[f])
    for url in [r["source_url"], r["regulator_url"], *r["sources"]]:
        assert url.startswith("https://") and " " not in url, f"{code}: {url}"
    assert r["sources"], code
    assert date.fromisoformat(r["last_verified"]) <= UPDATED
    effective = date.fromisoformat(r["effective_date"])
    assert (r["status"] == "enacted_not_yet_effective") == (effective > UPDATED), f"{code}: status vs effective_date"
    assert r["children_age_threshold"] is None or 0 < r["children_age_threshold"] < 100, code
    for field, note in (("dsar_deadline", "dsar_notes"), ("breach_deadline", "breach_notes")):
        if (period := r[field]) is not None:
            assert set(period) == {"value", "unit"} and period["unit"] in UNIT_HOURS, f"{code}.{field}"
            assert isinstance(period["value"], int) and 0 < period["value"] < 1000, f"{code}.{field}"
            # as the law states it: the note beside it names the same period, in the same unit
            number = "|".join({str(period["value"]), {1: "one", 2: "two"}.get(period["value"], "")} - {""})
            unit = {"hours": "hours?", "days": "(?:calendar )?days?", "business days": "(?:business|working) days?",
                    "months": "months?"}[period["unit"]]
            assert re.search(rf"\b(?:{number})[ -]{unit}\b", r[note], re.IGNORECASE), f"{code}.{field} vs {note}"


@pytest.mark.parametrize("code", CODES)
def test_consent(code):
    raw = REG.records[code]["consent"]
    assert raw["profile"] in REG.meta["consent_profiles"], code
    assert isinstance(raw["honor_gpc_signal"], bool), code
    for kind, override in raw.get("tracking", {}).items():
        assert kind in TRACKING_TYPES, f"{code}: {kind}"
        assert set(override) <= {"opt_in_required", "opt_out_link_required", "notes"}, f"{code}: {override}"
    consent = REG.consent(REG.records[code])
    assert all(isinstance(t["opt_in_required"], bool) for t in consent["tracking"].values())


def test_states_share_the_federal_transfer_rules():
    """evaluate_cross_border_transfer answers 'US' with the federal verdict and no routing note, so nobody is asked
    for a state: that holds only while no state has transfer rules of its own."""
    for country_code, entry in REG.meta["fragmented"].items():
        federal = REG.transfer_rules(REG.records[entry["federal"]])
        for code, record in REG.records.items():
            if country(code) == country_code:
                assert REG.transfer_rules(record) is federal, code


@pytest.mark.parametrize("code", CODES)
def test_transfer(code):
    raw, r = REG.raw[code], REG.records[code]
    if "inherits" in raw:
        assert "transfer" not in raw, f"{code}: inheriting records take the parent's transfer rules"
    t = r["transfer"]
    if "same_as" in t:
        assert set(t) == {"same_as"} and "same_as" not in REG.records[t["same_as"]]["transfer"]
        return
    assert all(valid_ref(x) for x in t.get("adequate", [])), code
    for key, entry in t.get("conditional", {}).items():
        assert valid_ref(key) and entry["mechanism"] and entry["note"], f"{code}: {key}"
    for key, entry in t.get("prohibited", {}).items():
        assert valid_ref(key) and entry["note"], f"{code}: {key}"
        assert set(entry.get("data_categories", [])) <= {"standard", "sensitive", "children"}
    assert t.get("mechanisms"), f"{code}: transfer rules need mechanisms for non-adequate destinations"
    assert t.get("restricted_risk", "medium") in RISKS
    assert isinstance(t.get("domestic_free", True), bool)


def test_references_exist():
    for code, raw in REG.raw.items():
        if "inherits" in raw:
            assert raw["inherits"] in REG.raw and "inherits" not in REG.raw[raw["inherits"]], code
        for sub in raw.get("sub_jurisdictions", []):  # may lack a record: routing then says its law is not covered
            assert CODE.fullmatch(sub) and (sub.startswith(code + "-") or code == "EU"), f"{code}: {sub}"


def test_eu_members_inherit_the_baseline():
    members = set(REG.groups["EU"])
    assert {c for c, r in REG.raw.items() if r.get("inherits") == "EU"} == members
    assert set(REG.records["EU"]["sub_jurisdictions"]) == members
