# Changelog

Notable changes to this project, newest first. Each released version links to its full release notes. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.2.4] - 2026-12-04

One fix. The server, its tools and the registry are otherwise unchanged.

### Fixed

- **The short transfer verdict now says when the origin has its own privacy law that the registry does not cover.** `evaluate_cross_border_transfer` answers a transfer from Alberta or British Columbia (`CA-AB`, `CA-BC`) with Canada's rules, because the registry does not hold those provinces' own laws yet. The short verdict now carries `"own_law_not_covered": true` in that case, so the verdict is read as a baseline only. Before, only the full result (`detail=true`) said so, in its `routing` note.
  - Nothing else is flagged. Where the country's law is the one that applies (`CA-ON`, `US-WY`, `US`), the verdict is unchanged.

## [0.2.3] - 2026-12-04

One fix. The server, its tools and the registry are otherwise unchanged.

### Fixed

- **`search_privacy_rules` now says when a state or province is answered with its country's record.** A state or province without a record of its own (`US-WY`, `CA-ON`, `DE-BY`) is answered from its country's record, as in the other tools. The short search result now carries `"resolved_via": "parent"` when that happens, the same value the full results give in their `routing` note. Before, "US-WY breach" returned the federal value (60 days, `PRIVACY:US-FEDERAL:BREACH_NOTIFY`) with nothing to say that it is not Wyoming's own rule.
  - For a US state the values are the federal sectoral rules only, and the state's own breach notification statute also applies. The tool description tells the assistant to say so.
  - `"own_law_not_covered": true` is added when the state or province has its own privacy law that the registry does not cover yet (`CA-AB`, `CA-BC`): the country's values are then a baseline only.
  - A state or province with its own record (`US-CA`, `CA-QC`) is not flagged.

## [0.2.2] - 2026-12-04

One fix. The server, its tools and the registry are otherwise unchanged.

### Fixed

- **The full transfer result no longer asks for a US state.** With `detail=true`, `evaluate_cross_border_transfer` from `US` carried a `routing` note that said obligations depend on the state and listed the 25 states to choose from. The US transfer rules are federal and the same in every state, so the note made the assistant ask a question whose answer changes nothing. The note is gone, and the result is about 750 characters shorter. `origin.requested` (`US`) and `origin.code` (`US-FEDERAL`) still show which record answered.
  - The other routing notes of a transfer are unchanged: the EU GDPR fallback for an origin without a record, and the note for a state without a record of its own (`US-WY`).
  - `get_jurisdiction_compliance`, `get_consent_requirements`, `compare_jurisdictions` and `search_privacy_rules` still say when `US` needs a state, because their answers do depend on it.

## [0.2.1] - 2026-12-04

Two fixes. The server, its tools and the registry are otherwise unchanged.

### Fixed

- **`search_privacy_rules` now says when a query names the US without a state.** The result then carries `"needs_subnational_resolution": true`, the flag `get_jurisdiction_compliance("US")` already returns. The values are the federal sectoral rules (`PRIVACY:US-FEDERAL`), not a state's law: "US breach notification deadline" returns 60 days, where California's is 30 days. In 0.2.0 that result had no flag, so the federal value could be read as the rule for the whole country. The assistant is told to ask which state applies and to search again with its code (`US-CA`).
  - A query that names a state (`US-CA`, `California`) or `US-FEDERAL` itself is not flagged.
  - The short transfer verdict is not flagged for a `US` origin, because it needs no state: every state's transfer rules are the federal ones, and a test now checks that this stays true.
- **Error messages keep their opening quote.** An error that starts with the rejected input read `Germany' is not a jurisdiction code`; it now reads `'Germany' is not a jurisdiction code`.

## [0.2.0] - 2026-12-04

Deadline and threshold questions now get a rule ID and an exact value instead of a full record. A new search tool answers in about 70 tokens where a jurisdiction lookup takes about 2,000, the transfer check gives its verdict in about 25 instead of about 900, and every record and rule has a canonical ID. Deadlines are now given in the unit the law itself uses and are never converted. **This release changes what `evaluate_cross_border_transfer` returns and renames the two deadline fields of every record.**

### Added

- **`search_privacy_rules(query, limit=3, detail=false)`**: finds rules by jurisdiction and topic and returns only IDs and values. Name the jurisdiction by code (`GB`, `US-CA`), law (`GDPR`, `CCPA`) or name (`Germany`), and optionally the rule. It returns up to 3 matches (50 at most), each with `id`, `title`, `score`, `value` and `unit`. The rules are `DSAR`, `BREACH_NOTIFY`, `CONSENT`, `CHILDREN` (years), `SENSITIVE`, `GPC` and `TRANSFER`. A `null` value means the law sets no fixed number.
  - `total` says how many rules matched. When it is larger than the number returned, call again with a higher `limit`: a jurisdiction has 7 rules, so `California` returns 3 of 7 by default.
  - An exact rule ID in the query (`PRIVACY:US-CA:BREACH_NOTIFY`) returns that rule alone, with no ranking.
  - A query that names a jurisdiction but no rule lists that jurisdiction's rules in a fixed order.
  - Each rule scores the share of the query's words it covers. Matches under 0.45 are dropped.
  - `"fallback": true` means no jurisdiction was recognized, or it has no record, and the values are the EU GDPR baseline.
  - `detail=true` adds `note`, `source_url` and `last_verified` to each match, and the disclaimer and registry version to the result. A value is the headline number only: the note holds its conditions, its exceptions and who must be told by when, so read it before acting on a deadline. It costs about 200 tokens for one rule (120 to 380), where the full record takes about 2,000.
  - Results for the last 512 queries are cached.
- **Canonical IDs.** Every jurisdiction record is `PRIVACY:<code>` (`PRIVACY:US-CA`) and every rule in it `PRIVACY:<code>:<RULE>` (`PRIVACY:US-CA:BREACH_NOTIFY`). Jurisdiction summaries, full records and the `privacy://registry/frameworks` resource carry the ID in a new `id` field next to `code`. Every tool takes an ID wherever it takes a code.
- **Law names as codes.** `GDPR`, `EU-GDPR`, `UK GDPR`, `CCPA`, `CPRA`, `LGPD`, `PIPL`, `DPDP`, `DIFC` and `ADGM` work wherever a code does, and so does a member state written with its union (`EU-DE`).
- `detail` parameter on `evaluate_cross_border_transfer` (see Changed).
- `benchmark_mcp.py`: measures the lean results against three targets, which are canonical IDs only, at most 120 tokens for a 3-result search and a warm p95 under 15 ms. Run it with `uv run python benchmark_mcp.py`.
- The server instructions and the README point to the ASVS security assistant's `get_hipaa_mapping` for the HIPAA Security Rule (#10).
- `SECURITY.md`: report vulnerabilities through GitHub private vulnerability reporting (#8).

### Changed

- **Deadlines are returned as the law states them, and never converted.** `dsar_sla_days` and `breach_notification_hours` are replaced by `dsar_deadline` and `breach_deadline`. Each is `{"value": 30, "unit": "days"}`, or `null` when the law sets no fixed period. The unit is `hours`, `days` (calendar days), `business days` or `months`. This applies to `get_jurisdiction_compliance`, to the rows and the `strictest` values of `compare_jurisdictions`, and to `value` and `unit` in `search_privacy_rules`.
  - Deadlines that were stored as hours or days but are stated otherwise now read as the law does:

    | Record | Field | 0.1.x | 0.2.0 |
    |---|---|---|---|
    | `BR` | breach | 72 hours | 3 business days |
    | `SG` | breach | 72 hours | 3 days |
    | `US-VT` | breach | 336 hours | 14 business days |
    | `US-CA` | breach | 1,080 hours | 30 days |
    | `US-LA` | breach | 1,680 hours | 60 days |
    | Other US states and `US-FEDERAL` | breach | 720, 1,080 or 1,440 hours | 30, 45 or 60 days |
    | `EU` and its member states, `GB`, `AE-DIFC` | DSAR | 30 days | 1 month |
    | `AE-ADGM` | DSAR | 60 days | 2 months |

  - **California and Louisiana changed in substance.** Their old numbers added a second deadline to the first: the Attorney General's copy, due 15 days (California) or 10 days (Louisiana) after residents are told. The deadline recorded now is the one for notifying residents, and the note explains the second.
  - `compare_jurisdictions` still finds the shortest deadline. It shows that deadline as its own law states it, and to order different units it counts five business days as a week and twelve months as a year.
  - The server instructions tell the assistant to repeat a deadline in the unit returned and never to convert it.
  - The registry `schema_version` is now 2.0.0.
- **`evaluate_cross_border_transfer` returns a short verdict by default.** It now returns `id`, `to`, `status` and `risk`, plus `fallback` when the origin has no record. Pass `detail=true` for the result earlier versions returned: the reason, the legal mechanisms, warnings, transfer notes and sources.
- **The transfer check returns compact JSON text** in both modes, with no line breaks or indentation. Parse it as JSON as before.
- **Lean results carry `"advisory_only": true` but not the disclaimer or the registry version.** Both stay in the server instructions, the tool descriptions and every full result.
- `get_jurisdiction_compliance("US")` lists the states to choose from as IDs (`PRIVACY:US-CA`), and each row of `compare_jurisdictions` names its record by ID in `jurisdiction`.
- Every tool description ends with a rule for the assistant: cite the `id` exactly as returned, and never change or infer one.
- README: cut down to the essentials with links to the wiki (#5), and a Glama badge (#6). CONTRIBUTING: a full release checklist (#9), which now includes this changelog.

### Upgrading

If your code reads the transfer check, either pass `detail=true` to keep the old result or read the new fields:

| 0.1.x field | 0.2.0 default | With `detail=true` |
|---|---|---|
| `adequacy_status` | `status` | `adequacy_status` |
| `risk_level` | `risk` | `risk_level` |
| `origin.code` | `id` (`PRIVACY:<origin>:TRANSFER`) | `origin.code`, and the new `origin.id` |
| `destination.code` | `to` | `destination.code` |
| `routing.fallback_applied` | `fallback` | `routing.fallback_applied` |
| `reason`, `required_mechanisms`, `warnings`, `sources` | not returned | unchanged |

Code that reads a deadline from a record or a comparison must read the new fields: `dsar_sla_days` is now `dsar_deadline.value` with `dsar_deadline.unit`, and `breach_notification_hours` is now `breach_deadline.value` with `breach_deadline.unit`. Do not assume days or hours: read the unit.

Code that reads `options` from `get_jurisdiction_compliance("US")` or `jurisdiction` from a `compare_jurisdictions` row now gets IDs. Pass them back as they are, or drop the `PRIVACY:` prefix to get the code.

## [0.1.1] - 2026-12-02

### Changed

- README: a release badge (#1). The server and the registry are unchanged.

## [0.1.0] - 2026-12-02

First release.

### Added

- Four tools: `get_jurisdiction_compliance`, `evaluate_cross_border_transfer`, `get_consent_requirements` and `compare_jurisdictions`.
- A versioned registry of 70 jurisdictions: the EU and its 27 member states, the UK, Switzerland, 25 US states and the US federal sectoral rules, Canada and Quebec, Brazil, China, India, Japan, South Korea, Singapore, Australia, South Africa, the UAE with DIFC and ADGM, and Saudi Arabia. Every record has its sources and a last-verified date.
- Code routing: `US` asks for a state, a subdivision without its own record uses its country's, and an unmapped country returns the EU GDPR baseline, flagged as a fallback.
- The `privacy://registry/frameworks` resource: an index of every jurisdiction.
- Guardrails: every result is marked advisory, inputs are capped, and the server never writes files, opens network connections or starts processes.
- PyPI package `mcp-server-privacy-compliance-assistant`, a Docker image on ghcr.io and an MCP Registry entry.

[Unreleased]: https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/compare/v0.2.4...develop
[0.2.4]: https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/releases/tag/v0.2.4
[0.2.3]: https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/releases/tag/v0.2.3
[0.2.2]: https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/releases/tag/v0.2.2
[0.2.1]: https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/releases/tag/v0.2.1
[0.2.0]: https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/releases/tag/v0.2.0
[0.1.1]: https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/releases/tag/v0.1.1
[0.1.0]: https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/releases/tag/v0.1.0
