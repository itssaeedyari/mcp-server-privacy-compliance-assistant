# Copyright 2026 Saeed Yari
# SPDX-License-Identifier: Apache-2.0
"""The tools against the bundled registry: routing, transfers, consent, comparison and the guardrails."""

import asyncio
import json

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from privacy_mcp import server

from .test_mcp_protocol import TOOLS


def transfer(origin, destination, category="standard", detail=False):
    return json.loads(server.evaluate_cross_border_transfer(origin, destination, category, detail))


def consent(code, kind):
    return server.get_consent_requirements(code, kind)


def test_tools_registered_read_only():
    tools = asyncio.run(server.mcp.list_tools())
    assert {t.name for t in tools} == TOOLS and all(t.annotations.read_only_hint for t in tools)


def test_instructions_point_to_the_asvs_server_for_the_hipaa_security_rule():
    instructions = server.mcp.instructions
    assert "get_hipaa_mapping" in instructions and "Security Rule" in instructions
    assert "Privacy and Breach Notification Rules" in instructions


@pytest.mark.parametrize("call", [
    lambda: server.get_jurisdiction_compliance("GB"),
    lambda: server.get_jurisdiction_compliance("US"),
    lambda: transfer("GB", "US", detail=True),
    lambda: consent("US-CA", "advertising"),
    lambda: server.compare_jurisdictions(["GB", "BR"]),
])
def test_every_full_result_is_advisory(call):
    result = call()
    assert result["advisory_only"] is True and "not legal advice" in result["disclaimer"]
    assert result["registry"]["schema_version"] and result["registry"]["last_updated"]


@pytest.mark.parametrize("call", [
    lambda: transfer("GB", "US"),
    lambda: json.loads(server.search_privacy_rules("GDPR breach")),
    lambda: json.loads(server.search_privacy_rules("no such thing")),
])
def test_lean_results_keep_the_advisory_flag_and_nothing_else_of_the_envelope(call):
    result = call()
    assert result["advisory_only"] is True and "disclaimer" not in result and "registry" not in result


# ---------------------------------------------------------------- routing

@pytest.mark.parametrize("given, code", [("GB", "GB"), ("uk", "GB"), (" us_ca ", "US-CA"), ("ca-qc", "CA-QC"),
                                         ("EL", "GR"), ("br", "BR")])
def test_code_forms(given, code):
    result = server.get_jurisdiction_compliance(given)
    assert result["jurisdiction"]["code"] == code and "routing" not in result


def test_us_asks_for_a_state():
    result = server.get_jurisdiction_compliance("US")
    assert result["needs_subnational_resolution"] is True
    assert {"PRIVACY:US-CA", "PRIVACY:US-VA", "PRIVACY:US-CO", "PRIVACY:US-TX"} <= set(result["options"])
    assert "PRIVACY:US-FEDERAL" not in result["options"]
    assert result["federal_baseline"]["code"] == "US-FEDERAL"


def test_subdivision_without_a_record_uses_its_country():
    wy = server.get_jurisdiction_compliance("US-WY")
    assert wy["jurisdiction"]["code"] == "US-FEDERAL" and wy["routing"]["resolved_via"] == "parent"
    on = server.get_jurisdiction_compliance("CA-ON")
    assert on["jurisdiction"]["code"] == "CA" and not on["routing"]["own_law_not_covered"]
    ab = server.get_jurisdiction_compliance("CA-AB")
    assert ab["routing"]["own_law_not_covered"] and "does not cover" in ab["routing"]["message"]


def test_unmapped_country_falls_back_to_gdpr():
    result = server.get_jurisdiction_compliance("MX")
    assert result["jurisdiction"]["code"] == "EU" and result["routing"]["fallback_applied"] is True


def test_member_states_inherit_and_override():
    eu = server.get_jurisdiction_compliance("EU")["jurisdiction"]
    for code in ("DE", "FR", "IE"):
        member = server.get_jurisdiction_compliance(code)["jurisdiction"]
        assert member["inherits"] == "EU" and member["dsar_deadline"] == eu["dsar_deadline"]
        assert member["breach_deadline"] == eu["breach_deadline"] == {"value": 72, "unit": "hours"}
        assert member["regulator"] != eu["regulator"] and "sub_jurisdictions" not in member


def test_data_category_rules():
    children = server.get_jurisdiction_compliance("GB", "children")["category_rules"]
    assert children["age_threshold"] == 13
    assert server.get_jurisdiction_compliance("US-CA", "children")["category_rules"]["age_threshold"] == 16
    sensitive = server.get_jurisdiction_compliance("BR", "sensitive")["category_rules"]
    assert sensitive["consent"] == "explicit-opt-in" and sensitive["notes"]


def test_handoff_sample_values():
    """The core facts from the project brief, as the registry resolves them."""
    gb = server.get_jurisdiction_compliance("GB")["jurisdiction"]
    assert gb["consent_model"] == "opt-in" and gb["dsar_deadline"] == {"value": 1, "unit": "months"}
    assert gb["breach_deadline"] == {"value": 72, "unit": "hours"}
    ca = server.get_jurisdiction_compliance("US-CA")["jurisdiction"]
    assert (ca["consent_model"], ca["dsar_deadline"]) == ("opt-out", {"value": 45, "unit": "days"})
    br = server.get_jurisdiction_compliance("BR")["jurisdiction"]
    assert (br["consent_model"], br["children_age_threshold"]) == ("opt-in", 12)
    assert br["dsar_deadline"] == {"value": 15, "unit": "days"}


def test_deadlines_keep_the_unit_the_law_states():
    """Never converted: 3 business days is not 72 hours, 30 days is not 720 hours, one month is not 30 days."""
    def deadline(code, field):
        return server.get_jurisdiction_compliance(code)["jurisdiction"][field]

    assert deadline("BR", "breach_deadline") == {"value": 3, "unit": "business days"}
    assert deadline("US-CA", "breach_deadline") == {"value": 30, "unit": "days"}
    assert deadline("US-VT", "breach_deadline") == {"value": 14, "unit": "business days"}
    assert deadline("EU", "breach_deadline") == deadline("DE", "breach_deadline") == {"value": 72, "unit": "hours"}
    assert deadline("EU", "dsar_deadline") == {"value": 1, "unit": "months"}
    assert deadline("AE-ADGM", "dsar_deadline") == {"value": 2, "unit": "months"}
    assert deadline("US-IA", "breach_deadline") is None  # no fixed deadline in the law: no number here either
    (match,) = json.loads(server.search_privacy_rules("Brazil breach notification"))["matches"]
    assert (match["value"], match["unit"]) == (3, "business days")
    (match,) = json.loads(server.search_privacy_rules("PRIVACY:US-IA:BREACH_NOTIFY"))["matches"]
    assert match["value"] is None and "unit" not in match
    for result in (server.get_jurisdiction_compliance("US-CA"), server.compare_jurisdictions(["GB", "US-CA", "BR"])):
        assert "_hours" not in json.dumps(result) and "sla_days" not in json.dumps(result)


# ---------------------------------------------------------------- transfers

@pytest.mark.parametrize("origin, destination, status", [
    ("FR", "DE", "adequate"),         # intra-EEA
    ("GB", "FR", "adequate"),         # UK adequacy regulations
    ("BR", "DE", "adequate"),         # ANPD recognition of the EU
    ("US-CA", "US-TX", "adequate"),   # domestic
    ("GB", "GB", "adequate"),         # not a transfer
    ("GB", "US", "conditional"),      # UK Extension to the DPF
    ("DE", "US-CA", "conditional"),   # EU-US DPF; subdivisions match their country
    ("FR", "IN", "restricted"),
    ("CA-QC", "CA-ON", "restricted"),  # Law 25 covers transfers outside Quebec
    ("CN", "US", "restricted"),
])
def test_transfer_status(origin, destination, status):
    assert transfer(origin, destination)["status"] == status
    assert transfer(origin, destination, detail=True)["adequacy_status"] == status


def test_conditional_transfer_names_the_condition_and_the_fallback():
    result = transfer("FR", "US", detail=True)
    assert "Data Privacy Framework" in result["required_mechanisms"][0]
    assert any("2021/914" in m for m in result["required_mechanisms"][1:]) and result["risk_level"] == "low"


def test_restricted_transfer_lists_mechanisms():
    result = transfer("FR", "IN", detail=True)
    assert "2021/914" in result["required_mechanisms"][0] and result["risk_level"] == "medium"
    assert transfer("FR", "IN")["risk"] == "medium"
    assert transfer("FR", "IN", "sensitive")["risk"] == "high"
    assert transfer("CN", "US")["risk"] == "high"  # CAC approval regime


def test_us_bulk_sensitive_data_to_countries_of_concern():
    assert transfer("US-CA", "CN", "sensitive") == {"advisory_only": True, "id": "PRIVACY:US-CA:TRANSFER",
                                                    "to": "CN", "status": "prohibited", "risk": "high"}
    assert "28 CFR Part 202" in transfer("US-CA", "CN", "sensitive", detail=True)["reason"]
    standard = transfer("US-CA", "HK", detail=True)
    assert standard["adequacy_status"] == "restricted" and standard["risk_level"] == "high" and standard["warnings"]
    assert transfer("US-CA", "DE", "sensitive")["status"] == "adequate"  # no general US restriction
    assert transfer("IN", "US")["status"] == "adequate"  # DPDP negative list: nothing restricted yet


def test_transfer_to_the_eu_as_a_whole():
    assert transfer("GB", "EU")["status"] == "adequate"
    assert transfer("CN", "EU")["status"] == "restricted"


# ---------------------------------------------------------------- consent

def test_california_advertising():
    result = consent("US-CA", "advertising")
    assert (result["opt_in_required"], result["opt_out_link_required"], result["honor_gpc_signal"]) == (
        False, True, True)
    assert any("Do Not Sell" in c for c in result["mandatory_ui_controls"])


def test_eu_and_uk_analytics():
    assert consent("DE", "analytics")["opt_in_required"] is True
    assert consent("DE", "advertising")["opt_in_required"] is True
    uk = consent("GB", "analytics")  # DUAA 2025 statistics exemption: opt-out instead of consent
    assert uk["opt_in_required"] is False and uk["opt_out_link_required"] is True
    assert consent("GB", "advertising")["opt_in_required"] is True


def test_essential_never_needs_consent():
    for code in ("EU", "GB", "US-CA", "BR", "CN", "IN"):
        assert consent(code, "essential")["opt_in_required"] is False


# ---------------------------------------------------------------- comparison

def test_compare_finds_the_strictest_bar():
    result = server.compare_jurisdictions(["GB", "EU", "US-CA", "BR"])
    s = result["strictest"]
    assert s["consent_model"]["value"] == "opt-in" and "US-CA" not in s["consent_model"]["from"]
    assert s["dsar_deadline"] == {"value": 15, "unit": "days", "from": ["BR"]}
    # 72 hours (GB, EU) is shorter than Brazil's 3 business days and California's 30 days
    assert s["breach_deadline"] == {"value": 72, "unit": "hours", "from": ["GB", "EU"]}
    # 30 days (Switzerland) is shorter than one month (EU): 'from' never lists a law that states another period
    assert server.compare_jurisdictions(["EU", "CH"])["strictest"]["dsar_deadline"] == {
        "value": 30, "unit": "days", "from": ["CH"]}
    assert s["honor_gpc_signal"] == {"value": True, "from": ["US-CA"]}
    assert s["children_age_threshold"]["value"] == 16
    assert s["opt_in_required"]["advertising"] is True
    assert any("Do Not Sell" in c for c in s["mandatory_ui_controls"])
    assert {"consent_model", "dsar_deadline", "breach_deadline", "honor_gpc_signal"} <= set(result["differences"])


def test_compare_routes_codes():
    result = server.compare_jurisdictions(["US", "MX"])
    assert result["jurisdictions"]["US"]["jurisdiction"] == "PRIVACY:US-FEDERAL"
    assert result["jurisdictions"]["MX"]["jurisdiction"] == "PRIVACY:EU" and len(result["routing"]) == 2


# ---------------------------------------------------------------- errors

@pytest.mark.parametrize("call, message", [
    (lambda: server.get_jurisdiction_compliance("not a code"), "jurisdiction code"),
    (lambda: server.get_jurisdiction_compliance("GB", "medical"), "data_category"),
    (lambda: consent("GB", "fingerprinting"), "tracking_type"),
    (lambda: server.compare_jurisdictions(["GB"]), "2 to 30"),
    (lambda: server.compare_jurisdictions(["GB"] * 31), "limit"),
    (lambda: server.get_jurisdiction_compliance("X" * 100), "limit"),
    (lambda: server.search_privacy_rules("x" * 201), "limit"),
    (lambda: transfer("GB", "not a code"), "jurisdiction code"),
])
def test_bad_input_is_a_clear_error(call, message):
    with pytest.raises(ToolError, match=message):
        call()


def test_an_error_quotes_the_input_in_full():
    with pytest.raises(ToolError, match="^'Germany' is not a jurisdiction code"):
        server.get_jurisdiction_compliance("Germany")
