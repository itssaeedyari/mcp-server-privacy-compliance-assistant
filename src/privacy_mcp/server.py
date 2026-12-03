# Copyright 2026 Saeed Yari
# SPDX-License-Identifier: Apache-2.0
"""MCP server: multi-region data privacy compliance lookups, consent rules, cross-border transfer checks and
jurisdiction comparisons, all resolved from the bundled, versioned registry in data/.

Read-only by design: no file writes, network calls or subprocesses. Every tool result carries advisory_only: true.
"""

import functools
import inspect
import json
import sys
import time
from importlib.metadata import version

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations

from .registry import DATA_CATEGORIES, TRACKING_TYPES, choice, get_registry
from .security import audit_log, check_params

DISCLAIMER = ("Operational guidance from a community-maintained registry, not legal advice. Tell the user to confirm "
              "with qualified counsel before relying on it, and cite the jurisdiction's source_url.")
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
HIPAA_SECURITY_RULE = ("HIPAA here means the Privacy and Breach Notification Rules. For the Security Rule's safeguards "
                       "and the application security requirements that help implement them, call get_hipaa_mapping on "
                       "the ASVS security assistant (version 0.2.0 or later) if it is connected.")

mcp = MCPServer(
    "privacy-compliance-assistant",
    version=version("mcp-server-privacy-compliance-assistant"),
    instructions=("Data privacy and data protection obligations by jurisdiction, resolved from a verified, versioned "
                  "registry: GDPR (EU and each member state), UK GDPR, Swiss FADP, CCPA/CPRA and the other US state "
                  "privacy laws, US federal sectoral rules (HIPAA, COPPA), PIPEDA, Quebec Law 25, LGPD, PIPL, DPDP, "
                  "APPI, PIPA, PDPA, the Australian Privacy Act, POPIA, UAE PDPL, DIFC, ADGM and Saudi PDPL. Use these "
                  "tools whenever the conversation involves personal data, user consent, cookie banners, tracking, "
                  "privacy notices, data subject requests, breach notification, DPOs, children's data or moving "
                  "data between countries, even if the user names no law. Never answer statutory deadlines, "
                  "thresholds or penalties from memory: quote the values these tools return, with the jurisdiction "
                  "code and source_url. Codes are ISO 3166-1 alpha-2 (GB, DE, BR) or ISO 3166-2 (US-CA, CA-QC); CA "
                  "is Canada, US-CA is California. If a result has needs_subnational_resolution, ask the user which "
                  "state or province applies. If it has fallback_applied, say the answer is the GDPR baseline, not "
                  "local law. " + HIPAA_SECURITY_RULE + " " + DISCLAIMER),
)


def tool(fn):
    """Register a read-only tool with input caps, clear errors, the advisory flag and audit logging."""
    signature = inspect.signature(fn)

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        start, status, error = time.perf_counter(), "ok", None
        try:
            check_params(signature.bind(*args, **kwargs).arguments)
            reg = get_registry()
            return {"advisory_only": True, **fn(*args, **kwargs), "disclaimer": DISCLAIMER,
                    "registry": {"schema_version": reg.meta["schema_version"],
                                 "last_updated": reg.meta["last_updated"]}}
        except (ValueError, KeyError) as e:
            status, error = "error", type(e).__name__
            raise ToolError(str(e).strip("'\"")) from e
        except Exception as e:
            status, error = "error", type(e).__name__
            raise
        finally:  # metadata only: never the inputs or the results
            audit_log(event="tool_call", tool=fn.__name__, status=status, error=error,
                      latency_ms=round((time.perf_counter() - start) * 1000, 1))

    mcp.tool(annotations=READ_ONLY)(wrapper)
    return wrapper


def _public(record: dict) -> dict:
    """A record as tools show it: consent reduced to its headline, transfer rules resolved."""
    reg = get_registry()
    consent = reg.consent(record)
    return {**{k: v for k, v in record.items() if k not in ("consent", "transfer")},
            "consent": {k: consent[k] for k in ("profile", "honor_gpc_signal", "gpc_notes") if consent[k] is not None},
            "transfer": reg.transfer_rules(record)}


@tool
def get_jurisdiction_compliance(jurisdiction_code: str, data_category: str = "standard") -> dict:
    """Use whenever the user asks what a privacy law requires, or builds a feature that handles personal data for
    people in a country or state. Full compliance obligations for one jurisdiction: framework, regulator, consent
    model, lawful bases, data subject request (DSAR) deadline, breach notification window, DPO conditions,
    mandatory disclosures and UI controls, children's age threshold, maximum penalty, transfer rules, effective
    date and source_url. jurisdiction_code: ISO 3166-1 alpha-2 ('GB', 'DE', 'BR', 'IN') or ISO 3166-2 ('US-CA',
    'CA-QC'), or 'EU', 'US-FEDERAL', 'AE-DIFC', 'AE-ADGM'. data_category: standard, sensitive or children; adds
    the rules for that kind of data. 'US' alone returns the list of states to choose from; unmapped countries
    return the EU GDPR baseline with fallback_applied."""
    reg, category = get_registry(), choice(data_category, DATA_CATEGORIES, "data_category")
    record, note = reg.resolve(jurisdiction_code)
    if note and note.get("needs_subnational_resolution"):
        return {**note, "federal_baseline": _public(record)}
    category_rules = {
        "standard": {"consent_model": record["consent_model"],
                     "lawful_bases_required": record["lawful_bases_required"]},
        "sensitive": {"consent": record["sensitive_data_consent"], "notes": record["sensitive_data_notes"]},
        "children": {"age_threshold": record["children_age_threshold"], "notes": record["children_notes"]},
    }[category]
    result = {"jurisdiction": _public(record), "data_category": category, "category_rules": category_rules}
    if note:
        result["routing"] = note
    return result


@tool
def evaluate_cross_border_transfer(origin_code: str, destination_code: str, data_category: str = "standard") -> dict:
    """Use whenever personal data moves between countries: hosting or backups abroad, a foreign vendor or
    subprocessor, remote support, a parent company in another country. Evaluates the transfer under the origin's
    law: adequacy_status (adequate, conditional, restricted or prohibited), the legal mechanisms required (e.g. EU
    SCCs, UK IDTA, EU-US Data Privacy Framework, China CAC security assessment) and a risk_level. conditional
    means adequate only if a condition holds, such as the US recipient being certified under the Data Privacy
    Framework. data_category (standard, sensitive or children) matters for some rules, such as the US ban on
    sending bulk sensitive data to countries of concern. Codes as in get_jurisdiction_compliance."""
    return get_registry().evaluate_transfer(origin_code, destination_code, data_category)


@tool
def get_consent_requirements(jurisdiction_code: str, tracking_type: str) -> dict:
    """Use when designing a cookie or consent banner, adding analytics, ad pixels or tracking, or using user data
    to train AI, for people in a given jurisdiction. Returns opt_in_required (consent before it starts),
    opt_out_link_required (a visible opt-out, such as "Do Not Sell or Share"), honor_gpc_signal (whether Global
    Privacy Control / universal opt-out signals must be honored) and the elements the banner or notice must show.
    tracking_type: essential, analytics, advertising or ai_training. Codes as in get_jurisdiction_compliance."""
    reg, kind = get_registry(), choice(tracking_type, TRACKING_TYPES, "tracking_type")
    record, note = reg.resolve(jurisdiction_code)
    consent = reg.consent(record)
    result = {"jurisdiction": reg.summary(record), "tracking_type": kind, **consent["tracking"][kind],
              "honor_gpc_signal": consent["honor_gpc_signal"], "banner_elements": consent["banner_elements"],
              "consent_model": record["consent_model"], "mandatory_ui_controls": record["mandatory_ui_controls"]}
    if consent["gpc_notes"]:
        result["gpc_notes"] = consent["gpc_notes"]
    if note:
        result["routing"] = note
    return result


@tool
def compare_jurisdictions(jurisdiction_codes: list[str], data_category: str = "standard") -> dict:
    """Use when launching a feature or product in several countries or states, or when the user asks how privacy
    laws differ. Compares 2 to 30 jurisdictions side by side and returns the strictest overlapping requirement for
    each field (the highest common denominator: shortest DSAR and breach deadlines, opt-in if any jurisdiction
    needs it, highest children's age, every mandatory UI control), which jurisdictions set it, and the fields that
    differ. Example: ['GB', 'EU', 'US-CA', 'BR']."""
    return get_registry().compare(jurisdiction_codes, data_category)


@mcp.resource("privacy://registry/frameworks", mime_type="application/json",
              description="Index of every jurisdiction in the registry: code, framework, regulator, phase, status, "
                          "effective date, source URL and last-verified date.")
def frameworks_index() -> str:
    reg = get_registry()
    index = [reg.summary(r) | {"regulator_url": r["regulator_url"]} | ({"inherits": r["inherits"]} if "inherits" in r
                                                                       else {})
             for r in reg.records.values()]
    return json.dumps({"advisory_only": True, "disclaimer": DISCLAIMER, "schema_version": reg.meta["schema_version"],
                       "last_updated": reg.meta["last_updated"], "count": len(index),
                       "jurisdictions": sorted(index, key=lambda r: r["code"])}, indent=2, ensure_ascii=False)


def main() -> None:
    reg = get_registry()
    print(f"privacy-mcp: loaded {len(reg.records)} jurisdictions (registry {reg.meta['schema_version']}, "
          f"updated {reg.meta['last_updated']})", file=sys.stderr)
    mcp.run()


if __name__ == "__main__":
    main()
