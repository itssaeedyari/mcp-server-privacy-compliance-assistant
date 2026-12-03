# Contributing

Thanks for helping improve this project. Most contributions are registry updates: a law changes, a regulator issues a new rule, a deadline moves. Please read the content rules first: they are the things a pull request must never get wrong.

## Content rules

- **Every value needs an official source.** A changed deadline, threshold, penalty, age or adequacy decision must cite the legislation portal, official gazette or regulator page that states it, in the record's `sources`. Law-firm and IAPP trackers can support a change but not replace the official source.
- **`last_verified` is a promise.** Set it to the date you checked the record against its sources, and only then. Bump the registry's `last_updated` in `src/privacy_mcp/data/meta.json` in the same pull request.
- **Your own words.** Notes paraphrase the rule in a sentence or two. Do not paste long passages from statutes, regulator guidance or articles.
- **No real personal data or secrets.** Never put real personal data, credentials or tokens in code, tests, issues or pull requests.
- **Operational guidance, not legal advice.** Do not remove the `advisory_only` flag or the disclaimer from any tool result.

## How to contribute

This project follows gitflow. `main` holds released versions and `develop` is where new work comes together. Both branches are protected: nobody, maintainers included, can push or force-push to them. Every change goes in through a pull request, and CI (`test (3.11)` and `test (3.13)`) must pass before it can be merged.

1. **Open an issue.** Search the existing issues first, then use the [registry correction, bug report or feature request form](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/issues/new/choose). Typo fixes can skip to step 3.
2. **Agree on the approach in the issue.** For a new jurisdiction, name the law and its official source and wait for a maintainer to confirm.
3. **Fork the repository and branch from `develop`.**

   ```bash
   git clone https://github.com/<your-username>/mcp-server-privacy-compliance-assistant.git
   cd mcp-server-privacy-compliance-assistant
   git remote add upstream https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant.git
   git fetch upstream
   git switch -c feature/42-short-name upstream/develop
   ```

   Name the branch `feature/<issue>-<short-name>` for features, jurisdictions and documentation, `registry/<issue>-<code>` for corrections to a record, or `fix/<issue>-<short-name>` for bug fixes.
4. **Make the change and run the [checks](#checks).** Keep it to one change, with tests.
5. **Open a pull request into `develop`**, never into `main`. Fill in the template and write `Closes #42` in the description.
6. **Respond to the review.** Push new commits to the same branch; do not force-push once the review has started.
7. **A maintainer merges it.** Once CI passes and the review is approved, a maintainer squash-merges the pull request into `develop`. Your change ships to `main` with the next release.

By contributing, you agree that your contributions are licensed under the [Apache License 2.0](LICENSE).

## The registry

Records live in `src/privacy_mcp/data/jurisdictions/`, one file per region group. `meta.json` holds the schema version, the `last_updated` date, country groups (`@EU`, `@EEA`, `@US_COUNTRIES_OF_CONCERN`), the consent profiles and the routing rule for the United States.

| Field | Meaning |
|---|---|
| `code` | ISO 3166-1 alpha-2 (`GB`), ISO 3166-2 (`US-CA`, `CA-QC`), or a project code: `EU`, `US-FEDERAL`, `AE-DIFC`, `AE-ADGM` |
| `status`, `effective_date` | `in_force` or `enacted_not_yet_effective`; the test suite checks they agree with `last_updated` |
| `source_url`, `sources`, `last_verified` | The official text of the law, every source used to check the record, and when it was checked |
| `consent_model` | `opt-in`, `opt-out` or `notice` |
| `dsar_deadline` | Time to answer an access request, as the law states it: `{"value": 45, "unit": "days"}` or `{"value": 1, "unit": "months"}`; `null` when the law sets no fixed period. Never convert: see the rule below the table |
| `breach_deadline` | Deadline to report a breach, as the law states it: `{"value": 72, "unit": "hours"}` or `{"value": 3, "unit": "business days"}`; `null` when there is no fixed deadline. `breach_notes` says who must be told and covers thresholds |
| `dpo_mandatory_conditions` | snake_case conditions under which a DPO or equivalent is mandatory |
| `mandatory_disclosures`, `mandatory_ui_controls` | Privacy notice contents and the links or controls a UI must show |
| `sensitive_data_consent` | `explicit-opt-in`, `opt-in`, `opt-out` or `notice` |
| `children_age_threshold` | Highest age under which a child's data needs parental or opt-in consent |
| `consent` | A profile from `meta.json` plus `honor_gpc_signal` and per-tracking-type overrides |
| `transfer` | `adequate`, `conditional` and `prohibited` destinations, `mechanisms` for the rest, `restricted_risk`, `localization`, `notes`. US states use `{"same_as": "US-FEDERAL"}`; `domestic_free: false` marks sub-national regimes (Quebec, DIFC, ADGM) that restrict transfers to the rest of their own country |
| `inherits` | EU member states inherit every field from `EU` and override only what national law changes |

**Deadlines are recorded as the law states them, never converted.** The unit is `hours`, `days` (calendar days), `business days` or `months`. If the law says 30 days, record 30 days, not 720 hours; if it says 3 business days, not 72 hours; if it says one month, not 30 days. When a law sets several deadlines, record the one that starts at discovery or receipt and explain the others in the notes; do not add deadlines together. The note beside each deadline must name the same period in the same unit, and the test suite checks that it does.

**Correcting a record:** change the value, add the official source to `sources`, set `last_verified` and bump `last_updated` in `meta.json`. If the change is not in force yet, say so in the notes with its date rather than changing the value early.

**Adding a jurisdiction:** add a record with every field (see an existing record in the same file), add it to the phase sets in `tests/test_registry_data.py` if it belongs to the roadmap, and to the coverage table on the wiki's [Jurisdictions and Coverage](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/wiki/Jurisdictions-and-Coverage) page. Sub-national records must be listed in their country's `sub_jurisdictions`.

`tests/test_registry_data.py` checks every record: required fields and types, enums, https URLs, dates, consent profiles and overrides, transfer references and groups, inheritance, that each deadline is stated in its own note, and phase coverage.

## Releases and hotfixes (maintainers)

- **Release:** bump the version in `pyproject.toml` and `server.json` (see [Publishing](#publishing-maintainers)) through a normal pull request into `develop`. Then open a pull request from `develop` into `main` and merge it with **Create a merge commit**, never squash: a squash gives `main` a commit that `develop` does not have, and the next release pull request conflicts. After the merge, tag and publish the release on `main`:

  ```bash
  gh release create v0.1.0 --target main --generate-notes
  ```

- **Hotfix:** for an urgent fix (for example a wrong deadline), branch `hotfix/<issue>-<short-name>` from `main` and open a pull request into `main`. Merge it with a merge commit and publish a patch release as above. Then open a second pull request from the same branch into `develop`.

## Publishing (maintainers)

Publishing a GitHub release for a tag `vX.Y.Z` on `main` runs [`.github/workflows/release.yml`](.github/workflows/release.yml). It checks that the tag matches the version, runs lint and tests, builds the package, installs the built wheel in a clean environment to check it, and then publishes:

- the package to **PyPI**, with Trusted Publishing (GitHub's OIDC token; no API token is stored anywhere);
- a multi-arch (amd64, arm64) Docker image to **ghcr.io**, tagged `X.Y.Z`, `X.Y` and `latest`;
- the server to the **MCP Registry** (`io.github.itssaeedyari/mcp-server-privacy-compliance-assistant`), after PyPI, because the registry checks the `mcp-name` line in the package README.

Running the workflow by hand (**Actions → Release → Run workflow**) is a dry run: it builds, tests and publishes to **TestPyPI** only.

**One-time setup**

1. On [pypi.org](https://pypi.org/manage/account/publishing/) add a *pending publisher*: project `mcp-server-privacy-compliance-assistant`, owner `itssaeedyari`, repository `mcp-server-privacy-compliance-assistant`, workflow `release.yml`, environment `pypi`. Do the same on [test.pypi.org](https://test.pypi.org/manage/account/publishing/) with environment `testpypi`.
2. In the repository's **Settings → Environments**, create `pypi` and `testpypi`. Limit `pypi` to tags matching `v*` and, if you like, require your approval before it runs.
3. After the first release, open the `mcp-server-privacy-compliance-assistant` package under your GitHub profile's **Packages**, make it public, and link it to this repository.
4. The MCP Registry needs no setup: the workflow's GitHub login proves you own the `io.github.itssaeedyari/` namespace.

**Release checklist**

Before the release:

- [ ] Everything for the release is merged into `develop`, and CI is green.
- [ ] If tools or coverage changed, the wiki's [Tools Reference](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/wiki/Tools-Reference) and [Jurisdictions and Coverage](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/wiki/Jurisdictions-and-Coverage) pages are updated.
- [ ] If the README tour output changed, `docs/demo.gif` is re-rendered (see [Updating the demo GIF](#updating-the-demo-gif)).
- [ ] A pull request into `develop` bumps the version in `pyproject.toml` and in both `version` fields of `server.json`, with `uv lock` run afterwards. `tests/test_release_metadata.py` fails if they disagree. In the same pull request, [`CHANGELOG.md`](CHANGELOG.md) moves the Unreleased entries under a heading for the new version and date, and gets a link for it.
- [ ] Optional dry run: **Actions → Release → Run workflow** publishes to TestPyPI only. Then try the package: `uvx --index https://test.pypi.org/simple/ --index-strategy unsafe-best-match mcp-server-privacy-compliance-assistant@X.Y.Z`.

The release:

- [ ] Open a pull request from `develop` into `main` and merge it with **Create a merge commit**, never squash.
- [ ] Publish the release: `gh release create vX.Y.Z --target main --generate-notes`.
- [ ] Run `gh run watch` until every job of the Release workflow is green: PyPI, the ghcr.io image and the MCP Registry. PyPI never accepts the same version twice, so a fix after publishing needs a new patch version.

After the release:

- [ ] Open a pull request from `main` into `develop` and merge it with **Create a merge commit**, so `develop` is not behind `main`.
- [ ] Update the wiki: the Docker version pin on the [Installation](https://github.com/itssaeedyari/mcp-server-privacy-compliance-assistant/wiki/Installation) page, and any page whose setup steps changed.
- [ ] **Docker MCP Catalog** (`privacy-compliance-assistant`): if tools or their arguments changed, open a pull request to [docker/mcp-registry](https://github.com/docker/mcp-registry) that updates `servers/privacy-compliance-assistant/tools.json`. Docker's bot moves the pinned commit to the new `main` by itself.

Glama, mcp.so, awesome-mcp-servers and the MCP Registry mirrors need nothing: they pick up the release by themselves. Update a listing only if its description becomes wrong.

## Setup

```bash
uv sync --all-extras
```

## Checks

Run these before opening a pull request. CI runs the same ones on Python 3.11 and 3.13.

```bash
uv run ruff check .
uv run pytest
```

## Updating the demo GIF

If your change alters what the README tour shows (tool output, counts, setup commands), re-render it and commit the new `docs/demo.gif`:

```bash
uv run python scripts/make_demo_gif.py
```

It needs the DejaVu Sans Mono font. Every result in the tour comes from a real call to the tools at render time.

## Keeping the server read-only

No file writes, network calls or subprocesses in `src/`. `tests/test_read_only.py` enforces this. Every tool goes through the `@tool` decorator in `server.py`, which applies the input caps from `security.py`, adds the `advisory_only` flag and writes the audit log. A tool that returns compact JSON text (`search_privacy_rules`, `evaluate_cross_border_transfer`) is declared `-> str` and builds its result with `compact(_advisory(...))`. `uv run python benchmark_mcp.py` checks those results against the size, speed and ID targets.

## Pull requests

- Keep each pull request focused on one change, with tests.
- Do not commit generated files, local configs or secrets.
