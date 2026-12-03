# Copyright 2026 Saeed Yari
# SPDX-License-Identifier: Apache-2.0
"""The four tools against the bundled registry: routing, transfers, consent, comparison and the guardrails."""

import asyncio

import pytest
from mcp.server.mcpserver.exceptions import ToolError

from privacy_mcp import server

from .test_mcp_protocol import TOOLS


def transfer(origin, destination, category="standard"):
    return server.evaluate_cross_border_transfer(origin, destination, category)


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
    lambda: transfer("GB", "US"),
    lambda: consent("US-CA", "advertising"),
    lambda: server.compare_jurisdictions(["GB", "BR"]),
])
def test_every_result_is_advisory(call):
    result = call()
    assert result["advisory_only"] is True and "not legal advice" in result["disclaimer"]
    assert result["registry"]["schema_version"] and result["registry"]["last_updated"]


# ---------------------------------------------------------------- routing

@pytest.mark.parametrize("given, code", [("GB", "GB"), ("uk", "GB"), (" us_ca ", "US-CA"), ("ca-qc", "CA-QC"),
                                         ("EL", "GR"), ("br", "BR")])
def test_code_forms(given, code):
    result = server.get_jurisdiction_compliance(given)
    assert result["jurisdiction"]["code"] == code and "routing" not in result


def test_us_asks_for_a_state():
    result = server.get_jurisdiction_compliance("US")
    assert result["needs_subnational_resolution"] is True
    assert {"US-CA", "US-VA", "US-CO", "US-TX"} <= set(result["options"]) and "US-FEDERAL" not in result["options"]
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
        assert member["inherits"] == "EU" and member["dsar_sla_days"] == eu["dsar_sla_days"]
        assert member["breach_notification_hours"] == eu["breach_notification_hours"] == 72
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
    assert (gb["consent_model"], gb["dsar_sla_days"], gb["breach_notification_hours"]) == ("opt-in", 30, 72)
    ca = server.get_jurisdiction_compliance("US-CA")["jurisdiction"]
    assert (ca["consent_model"], ca["dsar_sla_days"]) == ("opt-out", 45)
    br = server.get_jurisdiction_compliance("BR")["jurisdiction"]
    assert (br["consent_model"], br["dsar_sla_days"], br["children_age_threshold"]) == ("opt-in", 15, 12)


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
    assert transfer(origin, destination)["adequacy_status"] == status


def test_conditional_transfer_names_the_condition_and_the_fallback():
    result = transfer("FR", "US")
    assert "Data Privacy Framework" in result["required_mechanisms"][0]
    assert any("2021/914" in m for m in result["required_mechanisms"][1:]) and result["risk_level"] == "low"


def test_restricted_transfer_lists_mechanisms():
    result = transfer("FR", "IN")
    assert "2021/914" in result["required_mechanisms"][0] and result["risk_level"] == "medium"
    assert transfer("FR", "IN", "sensitive")["risk_level"] == "high"
    assert transfer("CN", "US")["risk_level"] == "high"  # CAC approval regime


def test_us_bulk_sensitive_data_to_countries_of_concern():
    sensitive = transfer("US-CA", "CN", "sensitive")
    assert sensitive["adequacy_status"] == "prohibited" and sensitive["risk_level"] == "high"
    assert "28 CFR Part 202" in sensitive["reason"]
    standard = transfer("US-CA", "HK")
    assert standard["adequacy_status"] == "restricted" and standard["risk_level"] == "high" and standard["warnings"]
    assert transfer("US-CA", "DE", "sensitive")["adequacy_status"] == "adequate"  # no general US restriction
    assert transfer("IN", "US")["adequacy_status"] == "adequate"  # DPDP negative list: nothing restricted yet


def test_transfer_to_the_eu_as_a_whole():
    assert transfer("GB", "EU")["adequacy_status"] == "adequate"
    assert transfer("CN", "EU")["adequacy_status"] == "restricted"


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
    assert s["dsar_sla_days"] == {"value": 15, "from": ["BR"]}
    assert s["honor_gpc_signal"] == {"value": True, "from": ["US-CA"]}
    assert s["children_age_threshold"]["value"] == 16
    assert s["opt_in_required"]["advertising"] is True
    assert any("Do Not Sell" in c for c in s["mandatory_ui_controls"])
    assert {"consent_model", "dsar_sla_days", "honor_gpc_signal"} <= set(result["differences"])


def test_compare_routes_codes():
    result = server.compare_jurisdictions(["US", "MX"])
    assert result["jurisdictions"]["US"]["jurisdiction"] == "US-FEDERAL"
    assert result["jurisdictions"]["MX"]["jurisdiction"] == "EU" and len(result["routing"]) == 2


# ---------------------------------------------------------------- errors

@pytest.mark.parametrize("call, message", [
    (lambda: server.get_jurisdiction_compliance("not a code"), "jurisdiction code"),
    (lambda: server.get_jurisdiction_compliance("GB", "medical"), "data_category"),
    (lambda: consent("GB", "fingerprinting"), "tracking_type"),
    (lambda: server.compare_jurisdictions(["GB"]), "2 to 30"),
    (lambda: server.compare_jurisdictions(["GB"] * 31), "limit"),
    (lambda: server.get_jurisdiction_compliance("X" * 100), "limit"),
])
def test_bad_input_is_a_clear_error(call, message):
    with pytest.raises(ToolError, match=message):
        call()
