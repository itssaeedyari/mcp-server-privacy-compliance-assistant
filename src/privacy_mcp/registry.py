# Copyright 2026 Saeed Yari
# SPDX-License-Identifier: Apache-2.0
"""The jurisdiction registry: bundled JSON records, code routing and the logic behind every tool.

Every value a tool returns is read from data/: statutory timelines, thresholds and penalties never come from a
model's memory. Routing, in order: an exact record; "US" asks for a state; a subdivision without its own record
(US-WY, CA-ON) uses its country's record; any other code falls back to the EU GDPR baseline, flagged as such.

Canonical IDs: PRIVACY:<code> names a jurisdiction record and PRIVACY:<code>:<RULE> one rule in it (RULES below).
Every code parameter accepts both forms; search() answers with rule IDs and their values, no prose.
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
PREFIX = "PRIVACY:"
ALIASES = {"UK": "GB", "EL": "GR", "USA": "US",
           # law and free-zone names people type instead of a code
           "GDPR": "EU", "EU-GDPR": "EU", "UK-GDPR": "GB", "CCPA": "US-CA", "CPRA": "US-CA", "LGPD": "BR",
           "PIPL": "CN", "DPDP": "IN", "DIFC": "AE-DIFC", "ADGM": "AE-ADGM"}
CODE = re.compile(r"[A-Z]{2}(?:-[A-Z0-9]{1,8})?")
MIN_SCORE = 0.45
MAX_MATCHES = 50  # short matches are cheap, and comparing several jurisdictions needs every rule of each
# What a short search result keeps of a routing note (see Registry.resolve): the note's key, and its name there.
LEAN_FLAGS = {"fallback_applied": "fallback", "needs_subnational_resolution": "needs_subnational_resolution",
              "resolved_via": "resolved_via", "own_law_not_covered": "own_law_not_covered"}
# Rules a search can return, in the order shown when a query names only a jurisdiction:
# rule ID -> (title, record field with the value, unit, query words that select the rule).
# TRANSFER has no value of its own: evaluate_transfer answers it for a destination.
RULES = {
    "DSAR": ("DSAR response deadline", "dsar_deadline", None,
             "dsar dsars access request requests subject erasure deletion delete portability rights"),
    "BREACH_NOTIFY": ("Breach notification deadline", "breach_deadline", None,
                      "breach breaches incident incidents notify notification leak"),
    "CONSENT": ("Consent model", "consent_model", None,
                "consent opt-in opt-out optin optout cookie cookies banner tracking analytics advertising"),
    "CHILDREN": ("Children's consent age", "children_age_threshold", "years",
                 "child children minor minors age parental kids"),
    "SENSITIVE": ("Sensitive data consent", "sensitive_data_consent", None,
                  "sensitive special category health biometric"),
    "GPC": ("Honor Global Privacy Control", "honor_gpc_signal", None, "gpc global control signal signals"),
    "TRANSFER": ("Cross-border transfer rules", None, None,
                 "transfer transfers cross-border export adequacy scc sccs localization"),
}
# Where each rule keeps its note: the conditions, exceptions and who must be told by when that the number leaves out.
# GPC and TRANSFER keep theirs in the resolved consent and transfer rules; CONSENT has none.
NOTES = {"DSAR": "dsar_notes", "BREACH_NOTIFY": "breach_notes", "CHILDREN": "children_notes",
         "SENSITIVE": "sensitive_data_notes"}
# A deadline is stored and returned as the law states it, {"value": 3, "unit": "business days"}, and never converted.
# These weights only order deadlines to find the shortest: five business days make a week, twelve months a year.
UNIT_HOURS = {"hours": 1, "days": 24, "business days": 24 * 7 / 5, "months": 24 * 365 / 12}
RULE_WORDS = {rule: frozenset(words.split()) for rule, (_, _, _, words) in RULES.items()}
# Query words that name neither a jurisdiction nor a rule, so they do not lower a rule's score.
STOPWORDS = frozenset({"a", "about", "an", "and", "are", "as", "at", "be", "by", "can", "compliance", "data",
                       "deadline", "deadlines", "do", "does", "for", "from", "has", "have", "how", "i", "in", "is",
                       "it", "law", "laws", "long", "many", "much", "must", "my", "need", "of", "on", "or", "our",
                       "period", "personal", "privacy", "regulation", "requirement", "requirements", "rule", "rules",
                       "should", "that", "the", "this", "time", "to", "under", "user", "users", "vs", "we", "what",
                       "when", "which", "with", "within"})
WORD = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
CANONICAL = r"privacy:[a-z]{2}(?:-[a-z0-9]{1,8})?(?::[a-z_]+)?"
UPPER_CODE = re.compile(r"\b[A-Z]{2}(?:-[A-Z0-9]{1,8})?\b")  # in a sentence a bare code counts only in capitals
SUMMARY_FIELDS = ("code", "name", "region", "phase", "status", "framework", "regulator", "effective_date",
                  "last_verified", "source_url")


def _phrase(text: str) -> str:
    """'New  York', 'us_ca' and 'UK-GDPR' -> 'new york', 'us ca', 'uk gdpr': one spelling per name for lookups."""
    return re.sub(r"[\s_-]+", " ", text.lower())


def canonical(code: str, rule: str | None = None) -> str:
    """'US-CA' -> 'PRIVACY:US-CA'; with a rule, 'PRIVACY:US-CA:BREACH_NOTIFY'."""
    return f"{PREFIX}{code}:{rule}" if rule else PREFIX + code


def normalize_code(code: str) -> str:
    """'gb', 'UK', 'us_ca', 'PRIVACY:US-CA:DSAR', 'GDPR', 'EU-DE' -> 'GB', 'GB', 'US-CA', 'US-CA', 'EU', 'DE'."""
    c = str(code).strip().upper()
    if c.startswith(PREFIX):
        c = c[len(PREFIX):].split(":")[0]
    c = re.sub(r"[\s_]+", "-", c)
    c = ALIASES.get(c, c)
    c = re.sub(r"^EU-(?=[A-Z]{2}$)", "", c)  # 'EU-DE': a member state written with its union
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
        # One pattern for everything that names a jurisdiction in a sentence whatever its case: canonical IDs, law
        # names, hyphenated codes and jurisdiction names. Longest first, so 'UK GDPR' is not read as 'UK' and 'GDPR'.
        self._named = {_phrase(re.sub(r"\s*\(.*\)", "", r["name"])): code for code, r in self.records.items()}
        self._named |= {_phrase(a): code for a, code in ALIASES.items() if len(a) > 2}
        self._named |= {_phrase(code): code for code in self.records if "-" in code}
        phrases = sorted(self._named, key=len, reverse=True)
        self._mention = re.compile(rf"(?i)\b(?:{CANONICAL}|"
                                   + "|".join(re.escape(p).replace(r"\ ", r"[\s_-]+") for p in phrases) + r")\b")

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
            options = sorted(canonical(k) for k in self.records if country(k) == c and k != f["federal"])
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
        return {"id": canonical(record["code"]), **{k: record[k] for k in SUMMARY_FIELDS if k in record}}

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
        # 'US' without a state needs no note: every state's transfer rules are the federal ones (test_registry_data)
        if o_note and not o_note.get("needs_subnational_resolution"):
            result["routing"] = o_note
        return result

    # ------------------------------------------------------------------ search

    def _mentions(self, query: str) -> tuple[list[str], list[tuple[str, str]], str]:
        """(jurisdiction codes the query names, exact (code, rule) IDs it names, the rest of the query)."""
        if " " not in query and query.count(":") < 2:  # two colons: a rule ID, handled below
            try:  # the whole query is a code in any form: 'gb', 'us_ca', 'PRIVACY:BR'
                return [normalize_code(query)], [], ""
            except ValueError:
                pass
        codes, exact = [], []

        def named(m: re.Match) -> str:
            text = m.group(0)
            if text.lower().startswith(PREFIX.lower()):
                rule = text.upper().split(":")[2] if text.count(":") == 2 else None
                if rule in RULES:
                    exact.append((normalize_code(text), rule))
                else:
                    codes.append(normalize_code(text))
            else:
                codes.append(self._named[_phrase(text)])
            return " "

        def upper(m: re.Match) -> str:
            code = m.group(0)
            if "-" in code or code in self.records or code in ALIASES or code in self.meta["fragmented"]:
                codes.append(normalize_code(code))
                return " "
            return code

        rest = UPPER_CODE.sub(upper, self._mention.sub(named, query))
        return list(dict.fromkeys(codes)), list(dict.fromkeys(exact)), rest

    def _rule(self, record: dict, rule: str, score: float, detail: bool = False) -> dict:
        title, field, unit, _ = RULES[rule]
        m = {"id": canonical(record["code"], rule), "title": title, "score": round(score, 3)}
        if field:
            value = record["consent"][field] if rule == "GPC" else record[field]
            m |= value if isinstance(value, dict) else {"value": value, **({"unit": unit} if unit else {})}
        if detail:
            note = (self.consent(record)["gpc_notes"] if rule == "GPC" else self.transfer_rules(record).get("notes")
                    if rule == "TRANSFER" else record.get(NOTES.get(rule, "")))
            m |= {**({"note": note} if note else {}), "source_url": record["source_url"],
                  "last_verified": record["last_verified"]}
        return m

    @functools.lru_cache(maxsize=512)  # noqa: B019 - the registry is a process-wide singleton: nothing leaks
    def search(self, query: str, limit: int = 3, min_score: float = MIN_SCORE, detail: bool = False) -> dict:
        """{"matches": [{"id", "title", "score", "value", "unit"}], "total": n} for a query such as 'GDPR breach deadline',
        'PRIVACY:US-CA:DSAR' or 'California'. An exact rule ID answers alone. Otherwise the jurisdictions the query
        names are routed like any code, and each rule scores the share of the remaining words it covers; a query
        that names no rule lists the jurisdiction's rules in RULES order. "fallback": true when the answer is the
        EU GDPR baseline because no jurisdiction was named or the one named has no record;
        "needs_subnational_resolution": true when it is the federal baseline of a country named without its state
        (US); "resolved_via": "parent" when a state or province without a record is answered with its country's,
        plus "own_law_not_covered": true when it has a law of its own. total counts every
        match, so a caller sees when limit cut the list. detail: each match also carries its note, source_url and
        last_verified."""
        limit = min(max(1, limit), MAX_MATCHES)
        q = " ".join(str(query).split())
        if not q:
            return {"matches": [], "total": 0}
        codes, exact, rest = self._mentions(q)
        if exact:
            hits = [(self.resolve(code), rule) for code, rule in exact]
            notes = [note for (_, note), _ in hits]
            return self._found([self._rule(record, rule, 1.0, detail) for (record, _), rule in hits], notes, limit)
        resolved = [self.resolve(code) for code in codes] or [(self.records[self.baseline], {"fallback_applied": True})]
        records = list({record["code"]: record for record, _ in resolved}.values())
        words = [w for w in WORD.findall(rest.lower()) if w not in STOPWORDS]
        scores = {rule: sum(w in RULE_WORDS[rule] for w in words) / len(words) if words else 1.0 for rule in RULES}
        ranked = sorted((rule for rule in RULES if scores[rule] >= min_score and scores[rule] > 0),
                        key=lambda rule: -scores[rule])  # stable: ties keep RULES order
        matches = [self._rule(record, rule, scores[rule], detail) for rule in ranked for record in records]
        return self._found(matches, [note for _, note in resolved], limit)

    @staticmethod
    def _found(matches: list[dict], notes: list[dict | None], limit: int) -> dict:
        flags = {LEAN_FLAGS[k]: v for note in notes if note for k, v in note.items() if k in LEAN_FLAGS and v}
        return {"matches": matches[:limit], "total": len(matches), **(flags if matches else {})}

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
                "jurisdiction": canonical(record["code"]), "framework": record["framework"],
                "consent_model": record["consent_model"], "lawful_bases_required": record["lawful_bases_required"],
                "dsar_deadline": record["dsar_deadline"], "breach_deadline": record["breach_deadline"],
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

        def soonest(field):  # the shortest deadline, shown as its own law states it
            periods = {c: r[field] for c, r in rows.items() if r[field]}
            if not periods:
                return {"value": None, "from": []}
            length = {c: p["value"] * UNIT_HOURS[p["unit"]] for c, p in periods.items()}
            first = [c for c in periods if length[c] == min(length.values())]
            return {**periods[first[0]], "from": first}

        def union(field):
            return sorted({x for r in rows.values() for x in r[field]})

        strictest = {
            "consent_model": pick("consent_model", lambda v: max(v, key=CONSENT_STRICTNESS.index)),
            "lawful_bases_required": pick("lawful_bases_required", any),
            "dsar_deadline": soonest("dsar_deadline"),
            "breach_deadline": soonest("breach_deadline"),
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
