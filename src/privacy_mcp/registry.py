# Copyright 2026 Saeed Yari
# SPDX-License-Identifier: Apache-2.0
"""The jurisdiction registry: bundled JSON records, code routing and the logic behind every tool.

Every value a tool returns is read from data/: statutory timelines, thresholds and penalties never come from a
model's memory. Routing, in order: an exact record; "US" asks for a state; a subdivision without its own record
(US-WY, CA-ON) uses its country's record; any other code falls back to the EU GDPR baseline, flagged as such.
"""

import functools
import json
import re
from importlib.resources import files

DATA = files("privacy_mcp") / "data"
TRACKING_TYPES = ("essential", "analytics", "advertising", "ai_training")
DATA_CATEGORIES = ("standard", "sensitive", "children")
CONSENT_STRICTNESS = ("notice", "opt-out", "opt-in", "explicit-opt-in")  # least to most strict
RISKS = ("low", "medium", "high")
ALIASES = {"UK": "GB", "EL": "GR", "USA": "US"}
CODE = re.compile(r"[A-Z]{2}(?:-[A-Z0-9]{1,8})?")
SUMMARY_FIELDS = ("code", "name", "region", "phase", "status", "framework", "regulator", "effective_date",
                  "last_verified", "source_url")


def normalize_code(code: str) -> str:
    """'gb', 'UK', 'us_ca', ' US-CA ' -> 'GB', 'GB', 'US-CA', 'US-CA'."""
    c = re.sub(r"[\s_]+", "-", str(code).strip().upper())
    c = ALIASES.get(c, c)
    if not CODE.fullmatch(c):
        raise ValueError(f"'{str(code)[:20]}' is not a jurisdiction code. Use ISO 3166-1 alpha-2 (GB, BR, IN), "
                         "ISO 3166-2 (US-CA, CA-QC) or one of EU, US-FEDERAL, AE-DIFC, AE-ADGM.")
    return c


def country(code: str) -> str:
    return code.split("-")[0]


def choice(value: str, allowed: tuple, what: str) -> str:
    v = str(value).strip().lower()
    if v not in allowed:
        raise ValueError(f"{what} must be one of: {', '.join(allowed)}.")
    return v


def _merge_consent(base: dict, override: dict) -> dict:
    tracking = {t: {**base.get("tracking", {}).get(t, {}), **override.get("tracking", {}).get(t, {})}
                for t in {*base.get("tracking", {}), *override.get("tracking", {})}}
    return {**base, **override, "tracking": tracking}


class Registry:
    def __init__(self, meta: dict, records: list[dict]):
        self.meta, self.groups, self.baseline = meta, meta["groups"], meta["baseline"]
        self.raw: dict[str, dict] = {}
        for r in records:
            if r["code"] in self.raw:
                raise ValueError(f"duplicate jurisdiction code {r['code']}")
            self.raw[r["code"]] = r
        self.records = {code: self._inherit(code) for code in self.raw}

    def _inherit(self, code: str) -> dict:
        r = self.raw[code]
        if "inherits" not in r:
            return r
        base = {k: v for k, v in self._inherit(r["inherits"]).items() if k != "sub_jurisdictions"}
        return {**base, **r, "consent": _merge_consent(base["consent"], r.get("consent", {}))}

    # ------------------------------------------------------------------ routing

    def resolve(self, code: str) -> tuple[dict, dict | None]:
        """(record, routing note or None). The note says when the answer is not an exact match."""
        c = normalize_code(code)
        if c in self.records:
            return self.records[c], None
        fragmented = self.meta["fragmented"]
        if c in fragmented:
            f = fragmented[c]
            options = sorted(k for k in self.records if country(k) == c and k != f["federal"])
            return self.records[f["federal"]], {"requested": c, "needs_subnational_resolution": True,
                                                "message": f["message"], "options": options}
        parent = country(c)
        if parent in self.records or parent in fragmented:
            record = self.records[fragmented[parent]["federal"]] if parent in fragmented else self.records[parent]
            own_law = c in self.raw.get(parent, {}).get("sub_jurisdictions", [])
            message = (f"{c} has its own privacy law, which the registry does not cover yet: {record['code']} rules "
                       "are shown as a baseline only." if own_law else
                       f"No record of its own for {c}: {record['code']} rules apply there. Check for local laws the "
                       "registry does not cover yet (for US states, the state's data breach notification statute "
                       "always applies).")
            return record, {"requested": c, "resolved_via": "parent", "own_law_not_covered": own_law,
                            "message": message}
        return self.records[self.baseline], {
            "requested": c, "fallback_applied": True,
            "message": f"No mapping for {c} yet: returning the EU GDPR baseline as the high-water mark. Meeting it "
                       "usually meets local law, but check local rules (data localization, registration with the "
                       "regulator, local-language notices) before relying on it."}

    def summary(self, record: dict) -> dict:
        return {k: record[k] for k in SUMMARY_FIELDS if k in record}

    def consent(self, record: dict) -> dict:
        """The record's consent profile with its overrides applied."""
        c = record["consent"]
        profile = self.meta["consent_profiles"][c["profile"]]
        tracking = {t: {**profile["tracking"][t], **c.get("tracking", {}).get(t, {})} for t in TRACKING_TYPES}
        return {"profile": c["profile"], "honor_gpc_signal": c["honor_gpc_signal"], "gpc_notes": c.get("gpc_notes"),
                "tracking": tracking, "banner_elements": c.get("banner_elements", profile["banner_elements"])}

    # ------------------------------------------------------------------ transfers

    def expand(self, items) -> set[str]:
        out: set[str] = set()
        for i in items:
            out |= self.expand(self.groups[i[1:]]) if i.startswith("@") else {i}
        return out

    def transfer_rules(self, record: dict) -> dict:
        t = record["transfer"]
        return self.records[t["same_as"]]["transfer"] if "same_as" in t else t

    def _match(self, keys, destination: str) -> str | None:
        """First key (code, @group or * for any destination) that covers the destination. A group destination (EU)
        must be fully covered."""
        if "*" in keys:
            return "*"
        if destination in self.groups:
            members = self.expand(["@" + destination])
            return next((k for k in keys if members <= self.expand([k])), None)
        candidates = {destination, country(destination)}
        return next((k for k in keys if candidates & self.expand([k])), None)

    def evaluate_transfer(self, origin: str, destination: str, data_category: str = "standard") -> dict:
        category = choice(data_category, DATA_CATEGORIES, "data_category")
        o_code, d_code = normalize_code(origin), normalize_code(destination)
        o_rec, o_note = self.resolve(o_code)
        d_rec = self.records.get(d_code)  # the origin's law decides; the destination record is shown for context
        rules = self.transfer_rules(o_rec)
        mechanisms, warnings = [], []
        prohibited = rules.get("prohibited", {})
        hit = self._match(prohibited, d_code)
        blocked = hit and category in prohibited[hit].get("data_categories", DATA_CATEGORIES)
        if hit and not blocked:
            warnings.append(prohibited[hit]["note"])

        if o_code == d_code:
            status, reason = "adequate", "Origin and destination are the same jurisdiction: not a cross-border transfer."
        elif blocked:
            status, reason = "prohibited", prohibited[hit]["note"]
        elif hit:  # prohibited for other data categories: this one may go, under the conditions in the warning
            status, reason = "restricted", ("Some transfers to this destination are prohibited (see warnings); the "
                                            "rest need the mechanisms below.")
            mechanisms = list(rules.get("mechanisms", []))
        elif country(o_code) == country(d_code) and rules.get("domestic_free", True):
            status, reason = "adequate", "Same country: the origin's law places no restriction on domestic transfers."
        elif key := self._match(rules.get("adequate", []), d_code):
            status = "adequate"
            reason = (f"No transfer restriction applies from {o_code}: personal data may go to any destination the "
                      "law does not specifically restrict." if key == "*"
                      else f"The destination is on {o_rec['code']}'s list of adequate destinations"
                      + (f" (via {key[1:]})." if key.startswith("@") else "."))
        elif key := self._match(rules.get("conditional", {}), d_code):
            entry = rules["conditional"][key]
            status, reason = "conditional", entry["note"]
            mechanisms = [entry["mechanism"], *rules.get("mechanisms", [])]
        else:
            status = "restricted"
            reason = (f"The destination has no adequacy status under {o_rec['framework']}: use one of the "
                      "mechanisms below.")
            mechanisms = list(rules.get("mechanisms", []))

        if status == "prohibited" or warnings:  # a destination the law partly prohibits is high risk regardless
            risk = "high"
        elif status == "restricted":
            risk = rules.get("restricted_risk", "medium")
            if category != "standard":  # sensitive or children's data: one level up
                risk = RISKS[min(RISKS.index(risk) + 1, len(RISKS) - 1)]
        else:
            risk = "low"

        result = {"origin": self.summary(o_rec) | {"requested": o_code},
                  "destination": self.summary(d_rec) if d_rec else {"code": d_code},
                  "data_category": category, "adequacy_status": status, "risk_level": risk, "reason": reason,
                  "required_mechanisms": mechanisms, "warnings": warnings,
                  "origin_transfer_notes": rules.get("notes"), "origin_localization": rules.get("localization"),
                  "sources": o_rec.get("sources", [o_rec["source_url"]])}
        if o_note:
            result["routing"] = o_note
        return result

    # ------------------------------------------------------------------ comparison

    def compare(self, codes: list[str], data_category: str = "standard") -> dict:
        category = choice(data_category, DATA_CATEGORIES, "data_category")
        if not isinstance(codes, list) or not 2 <= len(codes) <= 30:
            raise ValueError("jurisdiction_codes must be a list of 2 to 30 codes.")
        rows, routing = {}, []
        for code in codes:
            record, note = self.resolve(code)
            if note:
                routing.append(note)
            consent = self.consent(record)
            rows[normalize_code(code)] = {
                "jurisdiction": record["code"], "framework": record["framework"],
                "consent_model": record["consent_model"], "lawful_bases_required": record["lawful_bases_required"],
                "dsar_sla_days": record["dsar_sla_days"], "breach_notification_hours": record["breach_notification_hours"],
                "dpo_mandatory_conditions": record["dpo_mandatory_conditions"],
                "sensitive_data_consent": record["sensitive_data_consent"],
                "children_age_threshold": record["children_age_threshold"],
                "honor_gpc_signal": consent["honor_gpc_signal"],
                "opt_in_required": {t: v["opt_in_required"] for t, v in consent["tracking"].items()},
                "mandatory_ui_controls": record["mandatory_ui_controls"], "max_penalty": record["max_penalty"]}

        def pick(field, best):
            vals = {c: r[field] for c, r in rows.items() if r[field] is not None}
            if not vals:
                return {"value": None, "from": []}
            v = best(vals.values())
            return {"value": v, "from": [c for c, x in vals.items() if x == v]}

        def union(field):
            return sorted({x for r in rows.values() for x in r[field]})

        strictest = {
            "consent_model": pick("consent_model", lambda v: max(v, key=CONSENT_STRICTNESS.index)),
            "lawful_bases_required": pick("lawful_bases_required", any),
            "dsar_sla_days": pick("dsar_sla_days", min),
            "breach_notification_hours": pick("breach_notification_hours", min),
            "sensitive_data_consent": pick("sensitive_data_consent", lambda v: max(v, key=CONSENT_STRICTNESS.index)),
            "children_age_threshold": pick("children_age_threshold", max),
            "honor_gpc_signal": pick("honor_gpc_signal", any),
            "opt_in_required": {t: any(r["opt_in_required"][t] for r in rows.values()) for t in TRACKING_TYPES},
            "dpo_mandatory_conditions": union("dpo_mandatory_conditions"),
            "mandatory_ui_controls": union("mandatory_ui_controls"),
        }
        differences = sorted(f for f in next(iter(rows.values()))
                             if f not in ("jurisdiction", "framework") and len({json.dumps(r[f]) for r in rows.values()}) > 1)
        result = {"data_category": category, "jurisdictions": rows, "strictest": strictest, "differences": differences,
                  "how_to_read": "strictest is the highest common denominator: build to it and you meet every "
                                 "jurisdiction listed for these fields. 'from' names the jurisdictions that set it."}
        if routing:
            result["routing"] = routing
        return result


@functools.cache
def get_registry() -> Registry:
    meta = json.loads((DATA / "meta.json").read_text(encoding="utf-8"))
    folder = DATA / "jurisdictions"
    records = [r for f in sorted(folder.iterdir(), key=lambda p: p.name) if f.name.endswith(".json")
               for r in json.loads(f.read_text(encoding="utf-8"))["jurisdictions"]]
    return Registry(meta, records)
