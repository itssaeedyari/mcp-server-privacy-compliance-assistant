# mcp-server-privacy-compliance-assistant

<!-- mcp-name: io.github.itssaeedyari/mcp-server-privacy-compliance-assistant -->

[![CI](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/actions/workflows/ci.yml/badge.svg)](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/itssaeedyari/mcp-server-privacy-compliance-assistant)](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/releases)
[![License](https://img.shields.io/github/license/itssaeedyari/mcp-server-privacy-compliance-assistant)](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/blob/main/LICENSE)
![Python](https://img.shields.io/badge/python-3.11%2B-blue)
![Status](https://img.shields.io/badge/status-experimental-yellow)
[![Glama MCP server](https://glama.ai/mcp/servers/itssaeedyari/mcp-server-privacy-compliance-assistant/badges/score.svg)](https://glama.ai/mcp/servers/itssaeedyari/mcp-server-privacy-compliance-assistant)

An **independent, community-maintained open-source [MCP](https://modelcontextprotocol.io) server** that gives your AI assistant the data privacy rules of 70 jurisdictions. It answers by where people live and where their data goes: what a law requires, what a consent banner must do, whether a cross-border transfer is allowed and how, and what the strictest common bar is when you launch in several places at once. It doesn't assume GDPR everywhere. Each answer comes from the regional law that applies: EU GDPR and each member state, UK GDPR, Swiss FADP, CCPA/CPRA and the other US state laws, PIPEDA and Quebec Law 25, LGPD, PIPL, DPDP, APPI, PIPA, PDPA, the Australian Privacy Act, POPIA, UAE PDPL, DIFC, ADGM and Saudi PDPL.

Statutory deadlines, thresholds and penalties come from a bundled, versioned registry where every record cites its official source and the date it was last checked. They never come from a model's memory.

![Quick tour: connect with uvx, look up Brazil's LGPD, consent rules for California and Germany, cross-border transfers and a four-region launch comparison](https://raw.githubusercontent.com/itssaeedyari/mcp-server-privacy-compliance-assistant/main/docs/demo.gif)

> **⚠️ Disclaimer & Legal Notice**
>
> * **Not legal advice.** Every tool result carries `"advisory_only": true`. Results are operational guidance for engineering and product teams, not legal counsel. Confirm with qualified counsel before you rely on them.
> * **Experimental release.** This is an experimental, community-maintained project, provided *"as-is"* without warranties of any kind. Laws change: check each record's `source_url` and `last_verified` date.
> * **No official affiliation.** This project is not affiliated with, endorsed, sponsored, or certified by any data protection authority, legislature or government named in it. See [NOTICE](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/blob/main/NOTICE).

## What it does

| Tool | Ask it | Returns |
|---|---|---|
| `search_privacy_rules` | "GDPR breach notification deadline", "How long for a DSAR in California?", "PRIVACY:BR:CHILDREN" | Up to 3 rule IDs (at most 50) with their value and unit, and `total`, the number that matched: `{"id":"PRIVACY:EU:BREACH_NOTIFY","title":"Breach notification deadline","score":1.0,"value":72,"unit":"hours"}`. With `detail=true`: each rule's note (its conditions, exceptions and who must be told by when), source and last-verified date. Rules: `DSAR`, `BREACH_NOTIFY`, `CONSENT`, `CHILDREN`, `SENSITIVE`, `GPC`, `TRANSFER` |
| `get_jurisdiction_compliance` | "What does LGPD require?", "What applies to children's data in Quebec?" | Framework, regulator, consent model, lawful bases, DSAR deadline, breach notification window, DPO conditions, mandatory disclosures and UI controls, children's age threshold, maximum penalty, transfer rules, effective date and sources. `data_category`: `standard`, `sensitive` or `children` |
| `evaluate_cross_border_transfer` | "Can we host UK user data in the US?", "Can our Chinese subsidiary send HR data to Germany?" | `status` (`adequate`, `conditional`, `restricted` or `prohibited`) and `risk`. With `detail=true`: the reason, the legal mechanisms required (EU SCCs, UK IDTA, EU-US Data Privacy Framework, China CAC security assessment and so on), warnings and sources |
| `get_consent_requirements` | "What does our cookie banner need in France?", "Do we have to honor GPC in Colorado?" | `opt_in_required`, `opt_out_link_required`, `honor_gpc_signal` and the elements the banner must show, for `essential`, `analytics`, `advertising` or `ai_training` |
| `compare_jurisdictions` | "We launch in the UK, EU, California and Brazil: what's the strictest bar?" | A side-by-side matrix, the strictest overlapping value per field (the highest common denominator), which jurisdictions set it, and the fields that differ |

**Resource:** `privacy://registry/frameworks` is the index of every jurisdiction, with its ID, code, framework, regulator, phase, status, effective date, source URL and last-verified date.

**IDs:** every jurisdiction record has a canonical ID, `PRIVACY:<code>` (`PRIVACY:US-CA`), and every rule in it `PRIVACY:<code>:<RULE>` (`PRIVACY:US-CA:BREACH_NOTIFY`). Results carry them in `id`, and every tool takes them wherever it takes a code, along with the law names `GDPR`, `CCPA`, `CPRA`, `LGPD`, `PIPL` and `DPDP`. `"fallback": true` on a lean result means the values are the EU GDPR baseline, not local law.

Parameters, limits and errors are in the [Tools Reference](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/wiki/Tools-Reference).

## Coverage

70 jurisdictions:

- **Core markets:** the EU (GDPR and the ePrivacy Directive) and all 27 member states, the UK, Switzerland, US federal rules (HIPAA, COPPA, GLBA, FERPA, FTC Act), California, Canada (PIPEDA), Quebec and Brazil.
- **APAC, Middle East and Africa:** China, India, Japan, South Korea, Singapore, Australia, South Africa, the UAE, DIFC, ADGM and Saudi Arabia.
- **US state privacy laws:** 24 states besides California.

Codes are ISO 3166 (`GB`, `DE`, `US-CA`, `CA-QC`) plus `EU`, `US-FEDERAL`, `AE-DIFC` and `AE-ADGM`. Where a point could only be confirmed from secondary sources, the data file's `open_questions` list says so: read them before relying on those fields. [Jurisdictions and Coverage](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/wiki/Jurisdictions-and-Coverage) lists every jurisdiction with its law, regulator, DSAR deadline, breach window and children's age, and explains how codes such as `US`, `UK` or an unmapped country are resolved.

## Quickstart

You need [uv](https://docs.astral.sh/uv/) (it installs Python 3.11+ for you if needed). The registry is part of the package, so there is nothing to download or build. Add the server to your client and it starts with `uvx mcp-server-privacy-compliance-assistant`.

### Connect a client

Ready-made configs are in [`examples/`](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/tree/main/examples).

| Client | Example | Where it goes |
|---|---|---|
| Claude Desktop | [`claude_desktop_config.json`](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/blob/main/examples/claude_desktop_config.json) | Settings > Developer > Edit Config |
| Cursor | [`cursor_mcp.json`](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/blob/main/examples/cursor_mcp.json) | `.cursor/mcp.json` (project) or `~/.cursor/mcp.json` |
| VS Code | [`vscode_mcp.json`](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/blob/main/examples/vscode_mcp.json) | `.vscode/mcp.json` (project), or **MCP: Open User Configuration** for every project |
| Claude Code | `claude mcp add privacy -- uvx mcp-server-privacy-compliance-assistant` | Run it in a terminal |
| Any client, via Docker | [`docker_mcp.json`](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/blob/main/examples/docker_mcp.json) | Your client's MCP config; see [Docker](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/wiki/Installation#docker) |

```json
{
  "mcpServers": {
    "privacy": {
      "command": "uvx",
      "args": ["mcp-server-privacy-compliance-assistant"]
    }
  }
}
```

VS Code uses `"servers"` instead of `"mcpServers"` and adds `"type": "stdio"` to the entry. Desktop apps may not see your shell's `PATH`: if the server does not start, replace `"uvx"` with the full path from `which uvx` (`where uvx` on Windows).

Then ask, for example: *"What does our cookie banner need for users in France and California?"*, *"Can we move our Brazilian customer database to AWS in Virginia?"* or *"We launch in Japan, Korea and India: compare the breach notification rules."*

pip, Docker, installing from source and configuration are covered in [Installation](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/wiki/Installation). If something does not work, see [Troubleshooting and FAQ](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/wiki/Troubleshooting-and-FAQ).

### Use it with the security assistants

The [OWASP ASVS](https://github.com/itssaeedyari/mcp-server-asvs-security-assistant) and [PCI DSS](https://github.com/itssaeedyari/mcp-server-pci-dss-compliance-assistant) assistants cover application security and payment card data. Connect all three for a product review that covers privacy law, secure design and card data: see [`examples/all_servers.json`](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/blob/main/examples/all_servers.json) and [Working with the Security Assistants](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/wiki/Working-with-the-Security-Assistants).

For HIPAA, the two servers split the work: this one covers the Privacy and Breach Notification Rules (under `US-FEDERAL`), and the ASVS assistant, from version 0.2.0, maps the Security Rule's safeguards to application security requirements with its `get_hipaa_mapping` tool.

## Example result

`search_privacy_rules` and `evaluate_cross_border_transfer` answer in one line of compact JSON, with IDs and values only. A deadline keeps the unit the law states (`72 hours`, `30 days`, `3 business days`, `2 months`) and is never converted. A value is the headline number: pass `detail=true` for the note that qualifies it before you act on it.

```json
{"advisory_only":true,"matches":[{"id":"PRIVACY:US-CA:DSAR","title":"DSAR response deadline","score":1.0,"value":45,"unit":"days"}],"total":1}
```

```json
{"advisory_only":true,"id":"PRIVACY:GB:TRANSFER","to":"US","status":"conditional","risk":"low"}
```

`evaluate_cross_border_transfer("GB", "US", detail=true)` adds the reasoning, shortened here:

```json
{
  "advisory_only": true,
  "adequacy_status": "conditional",
  "risk_level": "low",
  "reason": "Only to US organisations certified under the DPF that have opted into the UK Extension; otherwise IDTA or UK Addendum plus a transfer risk assessment.",
  "required_mechanisms": [
    "UK Extension to the EU-US Data Privacy Framework (UK-US data bridge)",
    "International Data Transfer Agreement (IDTA)",
    "UK Addendum to the EU Standard Contractual Clauses (Decision 2021/914)",
    "..."
  ],
  "origin": {
    "id": "PRIVACY:GB",
    "code": "GB",
    "framework": "UK GDPR & Data Protection Act 2018 (as amended by the Data (Use and Access) Act 2025) & PECR 2003",
    "source_url": "https://www.legislation.gov.uk/eur/2016/679/contents"
  },
  "disclaimer": "Operational guidance from a community-maintained registry, not legal advice. Tell the user to confirm with qualified counsel before relying on it, and cite the jurisdiction's source_url."
}
```

## Guardrails

- **Advisory only:** every tool result and the registry resource carry `"advisory_only": true`. Full results also carry a disclaimer telling the assistant to say the result is operational guidance, not legal advice; the two lean results leave it to the server instructions, to stay small.
- **Deterministic:** statutory timelines, thresholds and penalties are read from the registry. The server instructions tell the assistant never to answer them from memory, and to cite the `source_url`. Every tool description tells it to cite IDs exactly as returned.
- **Auditable:** every record has `effective_date`, `source_url`, `sources` and `last_verified`; the registry has a `schema_version` and `last_updated`. Changes go through pull requests that cite official sources (see [CONTRIBUTING](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/blob/main/CONTRIBUTING.md)).
- **Read-only and offline:** no file writes, network calls or subprocesses (enforced by a test). Inputs are capped and validated against the code format before use.

## Documentation

The [wiki](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/wiki) has the full documentation:

- [Installation](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/wiki/Installation): uvx, pip, Docker, from source, updating
- [Connecting Clients](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/wiki/Connecting-Clients): every client, tips, testing with the MCP Inspector
- [Tools Reference](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/wiki/Tools-Reference)
- [Jurisdictions and Coverage](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/wiki/Jurisdictions-and-Coverage): every jurisdiction, code resolution, data categories, consent profiles, sources
- [How It Works](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/wiki/How-It-Works): architecture, the registry, transfers, comparison, security model, configuration
- [Working with the Security Assistants](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/wiki/Working-with-the-Security-Assistants)
- [Troubleshooting and FAQ](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/wiki/Troubleshooting-and-FAQ)

## Contributing

Registry corrections with an official source are the most valuable contribution: use the [registry correction form](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/issues/new/choose). See [CONTRIBUTING](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/blob/main/CONTRIBUTING.md) for the gitflow process, content rules and the registry schema.

## License

Code and registry: [Apache License 2.0](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/blob/main/LICENSE). See [NOTICE](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/blob/main/NOTICE).
