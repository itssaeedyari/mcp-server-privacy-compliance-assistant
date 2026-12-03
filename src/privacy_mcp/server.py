# Copyright 2026 Saeed Yari
# SPDX-License-Identifier: Apache-2.0
"""MCP server: multi-region data privacy compliance lookups, consent rules, cross-border transfer checks and
jurisdiction comparisons, all resolved from the bundled, versioned registry in data/.

Read-only by design: no file writes, network calls or subprocesses. Every tool result carries advisory_only: true.
search_privacy_rules and evaluate_cross_border_transfer answer in compact JSON with canonical IDs and values only;
the notes, legal mechanisms and sources stay with get_jurisdiction_compliance and detail=true.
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

from .registry import DATA_CATEGORIES, TRACKING_TYPES, canonical, choice, get_registry
from .security import audit_log, check_params

DISCLAIMER = ("Operational guidance from a community-maintained registry, not legal advice. Tell the user to confirm "
              "with qualified counsel before relying on it, and cite the jurisdiction's source_url.")
READ_ONLY = ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)
HIPAA_SECURITY_RULE = ("HIPAA here means the Privacy and Breach Notification Rules. For the Security Rule's safeguards "
                       "and the application security requirements that help implement them, call get_hipaa_mapping on "
                       "the ASVS security assistant (version 0.2.0 or later) if it is connected.")
ID_NOTE = ("Returns exact canonical IDs from the local verified registry. NEVER modify, abbreviate, reformat, or "
           "infer IDs not present in the 'id' field. Always cite the exact 'id' string verbatim.")
IDS = ("Every record has a canonical id, PRIVACY:<code>, and every rule in it PRIVACY:<code>:<RULE> (for example "
       "PRIVACY:US-CA:BREACH_NOTIFY): cite them exactly as returned. Tools accept these IDs wherever they take a "
       "code. search_privacy_rules and evaluate_cross_border_transfer answer with IDs and values only: call "
       "get_jurisdiction_compliance, or pass detail=true to the transfer check, for the notes, legal mechanisms "
       "and sources.")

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
                  "code and source_url. A deadline (dsar_deadline, breach_deadline, or value and unit in a search "
                  "match) is given in the unit the law itself uses: hours, days, business days or months. Repeat it "
                  "in that unit and never convert it: say '30 days', not '720 hours', and '72 hours', not '3 days'. "
                  "Codes are ISO 3166-1 alpha-2 (GB, DE, BR) or ISO 3166-2 (US-CA, CA-QC); CA "
                  "is Canada, US-CA is California. If a result has needs_subnational_resolution, ask the user which "
                  "state or province applies. If it has fallback_applied, say the answer is the GDPR baseline, not "
                  "local law. " + IDS + " " + HIPAA_SECURITY_RULE + " " + DISCLAIMER),
)


def compact(payload: dict) -> str:
    return json.dumps(payload, separators=(",", ":"), ensure_ascii=False)


def _advisory(result: dict, full: bool = True) -> dict:
    """Every result is flagged advisory. Full results also carry the disclaimer and the registry version; lean ones
    leave them to the server instructions and the tool description, to stay small."""
    if not full:
        return {"advisory_only": True, **result}
    reg = get_registry()
    return {"advisory_only": True, **result, "disclaimer": DISCLAIMER,
            "registry": {"schema_version": reg.meta["schema_version"], "last_updated": reg.meta["last_updated"]}}


def tool(fn):
    """Register a read-only tool with input caps, clear errors, the advisory flag and audit logging. A tool declared
    to return str has built its own compact JSON text: it is sent as is, with no structured copy beside it."""
    signature = inspect.signature(fn)
    lean = signature.return_annotation is str

    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        start, status, error = time.perf_counter(), "ok", None
        try:
            check_params(signature.bind(*args, **kwargs).arguments)
            result = fn(*args, **kwargs)
            return result if lean else _advisory(result)
        except (ValueError, KeyError) as e:
            status, error = "error", type(e).__name__
            raise ToolError(str(e.args[0]) if e.args else str(e)) from e  # str(KeyError) would add quotes
        except Exception as e:
            status, error = "error", type(e).__name__
            raise
        finally:  # metadata only: never the inputs or the results
            audit_log(event="tool_call", tool=fn.__name__, status=status, error=error,
                      latency_ms=round((time.perf_counter() - start) * 1000, 1))

    wrapper.__doc__ = f"{fn.__doc__.strip()} {ID_NOTE}"
    mcp.tool(annotations=READ_ONLY, structured_output=False if lean else None)(wrapper)
    return wrapper


def _public(record: dict) -> dict:
    """A record as tools show it: consent reduced to its headline, transfer rules resolved."""
    reg = get_registry()
    consent = reg.consent(record)
    return {"id": canonical(record["code"]),
            **{k: v for k, v in record.items() if k not in ("consent", "transfer")},
            "consent": {k: consent[k] for k in ("profile", "honor_gpc_signal", "gpc_notes") if consent[k] is not None},
            "transfer": reg.transfer_rules(record)}


@tool
def search_privacy_rules(query: str, limit: int = 3, detail: bool = False) -> str:
    """Use first for a quick, exact answer to a deadline or threshold question, or to find the rule ID to cite:
    "GDPR breach notification deadline", "California DSAR", "PRIVACY:BR:CHILDREN". Name the jurisdiction by code
    (GB, US-CA), law (GDPR, CCPA, LGPD, PIPL, DPDP) or name (Germany), and optionally the rule: DSAR (deadline to
    answer an access request), BREACH_NOTIFY (deadline to report a breach), CONSENT (opt-in, opt-out or notice),
    CHILDREN (consent age), SENSITIVE (consent for sensitive data), GPC (whether Global Privacy Control must be
    honored) or TRANSFER. Returns up to limit (default 3, at most 50) matches, each with id
    (PRIVACY:<code>:<RULE>), title, score, value and unit, and total, the number of rules that matched: when total
    is larger than the number returned and the user wants them all (a jurisdiction has 7 rules), call again with
    limit set to total. A deadline's value and unit are the ones the law states (72 hours, 30 days, 3 business
    days, 2 months): repeat them as returned and never convert one unit into another. A null value means the law
    sets no fixed number. value is the headline number only: each rule also has a note with its conditions,
    exceptions and who must be told by when. Pass detail=true to add note, source_url and last_verified to each
    match, and do so before you give the user a deadline to act on; call get_jurisdiction_compliance with the id
    for the whole record. fallback: true means no jurisdiction was recognized, or it has no record, and the values
    are the EU GDPR baseline, not local law. needs_subnational_resolution: true means the query named the US
    without a state: the values are the federal sectoral rules only, so ask which state applies and search again
    with its code (US-CA). resolved_via: parent means the state or province named has no record of its own and
    the values are its country's: say so. For a US state they are the federal sectoral rules only, and the state's
    own breach notification statute also applies. own_law_not_covered: true means it has its own privacy law,
    which the registry does not cover."""
    return compact(_advisory(get_registry().search(query, limit, detail=detail), full=detail))


@tool
def get_jurisdiction_compliance(jurisdiction_code: str, data_category: str = "standard") -> dict:
    """Use whenever the user asks what a privacy law requires, or builds a feature that handles personal data for
    people in a country or state. Full compliance obligations for one jurisdiction: framework, regulator, consent
    model, lawful bases, data subject request (DSAR) deadline, breach notification window, DPO conditions,
    mandatory disclosures and UI controls, children's age threshold, maximum penalty, transfer rules, effective
    date and source_url. jurisdiction_code: ISO 3166-1 alpha-2 ('GB', 'DE', 'BR', 'IN') or ISO 3166-2 ('US-CA',
    'CA-QC'), or 'EU', 'US-FEDERAL', 'AE-DIFC', 'AE-ADGM'; a canonical ID ('PRIVACY:US-CA',
    'PRIVACY:US-CA:DSAR') or one of the law names GDPR, CCPA, LGPD, PIPL and DPDP also works. data_category:
    standard, sensitive or children; adds the rules for that kind of data. 'US' alone returns the list of states
    to choose from; unmapped countries return the EU GDPR baseline with fallback_applied."""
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
def evaluate_cross_border_transfer(origin_code: str, destination_code: str, data_category: str = "standard",
                                   detail: bool = False) -> str:
    """Use whenever personal data moves between countries: hosting or backups abroad, a foreign vendor or
    subprocessor, remote support, a parent company in another country. Evaluates the transfer under the origin's
    law and returns id (PRIVACY:<origin>:TRANSFER), to (the destination code), status (adequate, conditional,
    restricted or prohibited) and risk (low, medium or high). conditional means adequate only if a condition
    holds, such as the US recipient being certified under the Data Privacy Framework. Pass detail=true whenever
    the answer is not adequate, or the user needs to act on it: it adds the reason, the legal mechanisms required
    (e.g. EU SCCs, UK IDTA, China CAC security assessment), warnings and sources. data_category (standard,
    sensitive or children) matters for some rules, such as the US ban on sending bulk sensitive data to countries
    of concern. fallback: true means the origin has no record and the EU GDPR baseline was used.
    own_law_not_covered: true means the origin is a state or province with its own privacy law, which the registry
    does not cover: the verdict is its country's, a baseline only. Codes as in get_jurisdiction_compliance."""
    result = get_registry().evaluate_transfer(origin_code, destination_code, data_category)
    if detail:
        return compact(_advisory(result))
    lean = {"id": canonical(result["origin"]["code"], "TRANSFER"), "to": result["destination"]["code"],
            "status": result["adequacy_status"], "risk": result["risk_level"]}
    routing = result.get("routing", {})
    if routing.get("fallback_applied"):
        lean["fallback"] = True
    if routing.get("own_law_not_covered"):  # the only other case where the verdict may not be the law that applies
        lean["own_law_not_covered"] = True
    return compact(_advisory(lean, full=False))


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
    differ. Deadlines keep the unit each law states; to find the shortest, five business days count as a week and
    twelve months as a year. Example: ['GB', 'EU', 'US-CA', 'BR']."""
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
