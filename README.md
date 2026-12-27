# PyPrivacyCore

<!-- badges:start -->
[![PyPI Version](https://img.shields.io/pypi/v/pyprivacycore?logo=pypi&logoColor=white)](https://pypi.org/project/pyprivacycore/)
[![PyPI Downloads](https://img.shields.io/pypi/dm/pyprivacycore?label=downloads%2Fmonth&logo=pypi&logoColor=white)](https://pypistats.org/packages/pyprivacycore)
[![Python Versions](https://img.shields.io/badge/python-3.9%2B-blue?logo=python&logoColor=white)](https://pypi.org/project/pyprivacycore/)
[![License](https://img.shields.io/github/license/Mullassery/PyPrivacyCore)](https://github.com/Mullassery/PyPrivacyCore/blob/main/LICENSE)

[![CI](https://github.com/Mullassery/PyPrivacyCore/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/Mullassery/PyPrivacyCore/actions/workflows/ci.yml)

[![GitHub Stars](https://img.shields.io/github/stars/Mullassery/PyPrivacyCore?style=social)](https://github.com/Mullassery/PyPrivacyCore/stargazers)
[![GitHub Forks](https://img.shields.io/github/forks/Mullassery/PyPrivacyCore?style=social)](https://github.com/Mullassery/PyPrivacyCore/forks)
[![Last Commit](https://img.shields.io/github/last-commit/Mullassery/PyPrivacyCore)](https://github.com/Mullassery/PyPrivacyCore/commits/main)
[![Open Issues](https://img.shields.io/github/issues/Mullassery/PyPrivacyCore)](https://github.com/Mullassery/PyPrivacyCore/issues)
<!-- badges:end -->

Privacy governance building blocks for the [Mullassery MarTech stack](https://github.com/Mullassery/Mullassery), usable on their own.

- **Data classification**: maps field names to personal-data categories, including Art. 9 special categories, and shows the evidence for each match.
- **Legal basis**: checks that each declaration names one of the six Art. 6 bases, that it references an assessment where one is needed (for example an LIA for legitimate interests), and that special-category data names an Art. 9 condition.
- **Processing registry**: one declaration per processing activity, kept in each repository. From the declarations it generates:
  - the record of processing activities (Art. 30)
  - the personal-data inventory
  - data-flow diagrams (Mermaid)
  - processor and transfer registers
  - DPIA screening
  - the retention schedule
- **Retention decisions**: `RetentionPolicy.evaluate(...)` returns `RETAIN`, `DELETE`, `ANONYMIZE`, `RESTRICT` or `REVIEW`.
- **Breach register**: breach facts, a timeline, the 72-hour Art. 33 reference point, the controller's recorded notification decision, notification drafts, and a deadline check with webhook alerts.

> **Not legal advice.** PyPrivacyCore documents and checks declarations. It does not decide whether processing is lawful, whether a basis is appropriate, or whether a breach must be notified. Those are decisions for the controller. A clean `validate` run means the declarations are complete and consistent. It is not a compliance finding.

## What is tested

**Well**: automated tests run the real code, including failures, against the real database or service it needs. **Partly**: only some paths are tested, or a local stand-in replaces the outside service. **No**: no automated test runs it. Try anything not marked **Well** with your own setup before you rely on it.

| Area | Tested | How | Not tested |
|---|---|---|---|
| Checking declarations | **Well** | 40 unit tests, and the real declarations of the other repositories | Whether the software does what its declaration says |
| Retention schedules and plans | **Well** | Unit tests, including month ends and gaps | Each system carries out the plan itself |
| Records, processors, transfers, report | **Well** | Unit tests | No known gap |
| Breach register and deadlines | **Partly** | Unit tests | The alert to a real webhook service |
| Classifying fields | **Partly** | Unit tests on common field names | Free text, and languages other than English |

Last checked: 2026-12-23.

## Install

```bash
pip install pyprivacycore            # JSON declarations
pip install 'pyprivacycore[yaml]'    # also YAML
```

The package has no runtime dependencies and supports Python 3.9 and later.

## Processing declarations

Each repository keeps a file such as `privacy/processing.yaml`:

```yaml
processing_activities:
  - id: customer_profile_management
    repository: PyCustomerHub
    data_categories: [direct_identifier, online_identifier, behavioural, transactional]
    data_subject_categories: [customers, prospects]
    purposes: [customer_service, personalization]
    legal_basis:
      type: legitimate_interests
      assessment_reference: LIA-2026-001
    sources: [PyTagShield, orders_db]
    recipients: [Squid-CRM]
    destinations: [PyReverseETL]
    processors:
      - {name: Cloud host, dpa_reference: DPA-2026-07, location: EU}
    retention: {policy: customer_profile_standard}
    international_transfers: {possible: false}
    security: {encryption_at_rest: true, pseudonymization: true, access_control: rbac}
    profiling: {enabled: false}
    dpia: {reference: null, criteria: []}
```

Each field and what it covers:

| Field | Purpose |
|---|---|
| `legal_basis.type` | One of `consent`, `contract`, `legal_obligation`, `vital_interests`, `public_task` or `legitimate_interests`. |
| `legal_basis.assessment_reference` | Required for `legitimate_interests`, `legal_obligation` and `public_task`. |
| `legal_basis.art9_condition` | Required when any data category is special (`health`, `biometric`, `special_other`, `criminal`). |
| `international_transfers` | `possible`, `destination`, `mechanism` (`adequacy`, `scc`, `bcr` or `derogation`) and `tia_reference`. |
| `processors[]` | `name`, `role`, `dpa_reference` (the Art. 28 agreement), `location` and `subprocessor_of`. |
| `profiling` | `enabled`, `automated_decision`, `human_review` (required for Art. 22 decisions) and `special_category_allowed`. |
| `dpia` | `reference` and extra screening `criteria` (EDPB WP248). |

Declarations with a `consent` legal basis also need a check at run time against the consent record. That check is done with [pyconsent](https://github.com/Mullassery/PyConsent). The legal basis and consent are evaluated separately.

## CLI

```bash
pyprivacycore validate privacy/ --retention privacy/retention.json   # exit 1 on any error
pyprivacycore validate --deployment deploy/privacy/ --retention deploy/privacy/retention.json
pyprivacycore ropa privacy/          # Art. 30 record, JSON
pyprivacycore inventory privacy/
pyprivacycore flows privacy/         # Mermaid diagram
pyprivacycore processors privacy/
pyprivacycore transfers privacy/
pyprivacycore dpia privacy/
pyprivacycore schedule privacy/
pyprivacycore classify email ip_address health_notes
pyprivacycore retention privacy/retention.json --policy customer_profile_standard \
  --category behavioural --purpose analytics --jurisdiction EU --created-at 2025-01-01T00:00:00Z
pyprivacycore retention-plan privacy/retention-targets.yaml --retention deploy/retention.yaml
pyprivacycore report ../PyCustomerHub/privacy ../Squid-CRM/privacy ../Voxora-Studio/privacy \
  --retention deploy/retention.yaml -o ropa.md
```

You can pass files or directories; directories are searched for `*.json`, `*.yaml` and `*.yml`. Files whose name starts with `retention` (policies and retention targets) are not read as declarations. Run `validate` in each repository's CI; it also checks the repository's retention targets against its declarations.

### One report across the stack

`pyprivacycore report` takes the `privacy/` directories of several repositories and writes one Markdown (or `--format json`) document:

- a summary, then every finding, with `TODO` fields grouped under "Left to the deployment";
- the record of processing activities (Art. 30) and the declared security measures;
- DPIA screening per activity (Art. 35), processors (Art. 28) and international transfers;
- the activities that re-check consent at run time;
- the retention policy per activity, each repository's retention targets and, with `--retention`, the cutoffs the deployment's policies give;
- a data-flow diagram.

It exits 1 when there are errors, so it can gate a release. The report restates the declarations and their gaps. It does not establish that processing is lawful.

### Repository declarations and deployments

A repository's `privacy/processing.yaml` describes what the software does: which data it handles, for which purposes, from where and to where. Some fields are not the software's to decide: who the controller is, the legitimate interests assessment, the processors and their agreements, the transfer mechanism. A repository leaves those as values starting with `TODO`.

- **In the repository's CI:** `validate` reports each `TODO` (including `security` fields) as a `registry.placeholder` warning, so the declaration can be checked without inventing answers.
- **In a deployment:** the controller copies the declarations, fills the `TODO`s and runs `validate --deployment`. Then every placeholder is an error.

### Validation rules

| Rule | Severity |
|---|---|
| `registry.duplicate_id` | error |
| `registry.placeholder` | warning; error with `--deployment` |
| `registry.no_purpose` | error |
| `registry.unknown_category` | warning |
| `legal_basis.unknown` | error |
| `legal_basis.assessment_missing` | error |
| `legal_basis.art9_missing` | error |
| `legal_basis.art9_unknown` | error |
| `retention.missing` | error |
| `retention.unknown_policy` | error |
| `retention.targets_unknown_activity`, `retention.targets_repository`, `retention.targets_policy` | error: retention targets that do not match the declarations |
| `retention.no_targets` | info: a repository declares activities but ships no retention targets |
| `transfer.destination_missing` | error |
| `transfer.mechanism_missing` | error |
| `transfer.tia_missing` | warning |
| `security.*_undeclared` | warning |
| `processor.invalid` | error |
| `processor.dpa_missing` | warning |
| `dpia.screening_indicates` | warning: two or more criteria are met and no DPIA reference is recorded |
| `profiling.art22_safeguard` | error |
| `profiling.special_category` | error |

## Retention

```python
from datetime import datetime, timezone
from pyprivacycore import RetentionPolicy

policy = RetentionPolicy.from_dicts([
    {"id": "behavioural-eu", "data_category": "behavioural", "jurisdiction": "EU", "period": "P13M", "action": "ANONYMIZE"},
    {"id": "default", "period": "P24M", "action": "DELETE"},
])
decision = policy.evaluate(
    data_category="behavioural", purpose="analytics", jurisdiction="EU",
    created_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
)
decision.action   # RetentionAction.ANONYMIZE once 13 months have passed, RETAIN before that
```

How rules are applied:

- **No built-in periods.** Every period comes from your rules. The periods in `examples/` are illustrations only.
- **Most specific match wins.** The rule matching the most of category, purpose and jurisdiction applies. If several rules are equally specific, the one with the shortest period applies.
- **Gaps surface.** When no rule matches, the result is `REVIEW`, not `RETAIN`, so missing schedule entries show up.
- **Legal holds restrict.** `legal_hold=True` returns `RESTRICT`.

Applying a decision is each repository's job. Coverage depends on where the data lives:

- **Covered by the owning system:** primary stores, replicas, indexes, caches and exports.
- **Backups:** handled by the backup system's own expiry.
- **Copies in other systems:** these need erasure suppression, so deleted records are not re-imported. See [PyDSR](https://github.com/Mullassery/PyDSR) for the erasure registry the stack uses.

### Retention plans: one schedule, applied by each repository

A repository knows what it stores; the deployment decides how long to keep it.

1. **The repository** ships `privacy/retention-targets.yaml` (`retention-targets.v1`): each store it can clean up, with its data category, purpose, the timestamp that starts the clock, and the actions it supports.

   ```yaml
   schema: retention-targets.v1
   repository: Squid-CRM
   activity: squid_crm_records
   policy: squid_crm_records
   targets:
     - id: audience_exports
       data_category: contact
       purpose: crm_management
       clock: created_at
       actions: [DELETE]
   ```

2. **The deployment** writes the policy file (policy name -> rules, as above).
3. **`pyprivacycore retention-plan`** resolves one rule per target and prints a `retention-plan.v1` document. Each item is `DELETE` or `ANONYMIZE` with a `cutoff`: rows whose clock is at or before it have reached the end of their period. The cutoff never removes a row early, even across month ends.
4. **The repository applies the plan** to its own data and reports counts. For example, `pyprivacycore retention-plan ... | squid-crm-server retention` from cron.

Gaps and conflicts surface:

- A target with no matching rule is `REVIEW`: nothing is removed, and the command exits 3.
- A rule asking for an action the target does not support is an error.
- `build_plan` and `subtract_period` give the same results from Python.

## Incidents

```python
from pyprivacycore import Incident
inc = Incident("inc-7", detected_at=t, aware_at=t, description="export sent to wrong audience", systems=["PyReverseETL"])
inc.authority_deadline         # aware_at + 72h (Art. 33 reference point)
inc.warnings()                 # reminders while no decision is recorded
inc.record_decision(notify_authority=True, notify_subjects=False, rationale="...", decided_by="DPO")
```

`notify_authority` stays `None` until a person records the decision.

### Breach register and notifications

`pyprivacycore breach` keeps one register for the whole stack, in a YAML or
JSON file (`breach-register.v1`, written with mode `0600`):

```bash
pyprivacycore breach open breaches.yaml --id inc-7 --aware-at 2026-12-01T09:00Z \
    --description "export sent to the wrong CRM workspace" --system PyReverseETL --data-category contact --approx-subjects 120
pyprivacycore breach update   breaches.yaml inc-7 --measures "workspace purged; token rotated" --status contained
pyprivacycore breach decide   breaches.yaml inc-7 --notify-authority yes --notify-subjects no --rationale "..." --by DPO
pyprivacycore breach draft    breaches.yaml inc-7 --to authority > notification.md
pyprivacycore breach notified breaches.yaml inc-7 --to authority --reference DPA-2026-1
pyprivacycore breach check    breaches.yaml --alert-webhook https://alerts.example/hook
```

- **`draft`** writes the notification from the recorded facts under the
  Art. 33(3) headings (nature, contact point, consequences, measures), or
  Art. 34(2) for data subjects. Missing facts are marked to be provided in
  phases, and a late notification gets a "reasons for delay" section. A
  person reviews and sends it; PyPrivacyCore sends nothing to an authority
  or to data subjects.
- **`check`** exits `1` when an open breach is past its 72-hour reference
  point with no decision, or with a decision to notify the authority that is
  not recorded as sent. It also warns when notifying data subjects was
  decided but not recorded. Run it from a scheduler (Voxora's and the other
  repositories' schedulers have a `command` job for this).
- **`--alert-webhook`** POSTs the incidents needing attention, with their id,
  status, deadline and warnings only, never the description.

Whether a breach is notifiable is the controller's decision.

## Place in the stack

How the other repositories use PyPrivacyCore today:

- **[PyDSR](https://github.com/Mullassery/PyDSR):** `pydsr new --registry` reads the declarations and lists every repository that processes a data-subject category as a system for the request.
- **Validation in any repository:** `pyprivacycore validate` can run in that repository's CI on its own `privacy/processing.yaml`.

Planned, not built yet:

- **Declarations in the remaining repositories:** ClusterAudienceKit, PyOutreach, PyReverseETL, PyTagShield, Squid-CRM and Voxora-Studio already ship a `privacy/processing.yaml`.
- **StatGuardian:** checking data contracts against the declared categories and purposes.
- **ClusterAudienceKit:** profiling declarations and DPIA screening for segments.
- **QuillSift and MudFish:** using `classify_fields` for personal-data discovery.
- **PII detection and redaction for the [LLM Tooling & Intelligence](https://github.com/Mullassery#llm-tooling--intelligence) family:** PyPrivacyCore owns this for the family. Field classification extends to free text (prompts, model output, agent traces and document chunks), starting from OpenAnchor's regex patterns. Regex is the default backend, with Presidio or a local NER model as an extra. Detected kinds map to the existing personal-data categories, so redaction and the processing records share one vocabulary. Planned users:
  - PyInferenceManager, before a prompt leaves for a cloud provider.
  - PyAgentHound, when it ingests traces.
  - PyStreamPDF and PyStreamMCP, to flag PII in cached content and chunks.
  - PyVectorHound, to redact its reports.
  - OpenAnchor, which hands over its own redaction.

  Like the rest of PyPrivacyCore, redaction is a safety net, not a compliance finding.

## Development

```bash
python -m venv .venv && .venv/bin/pip install -e '.[dev]' ruff
.venv/bin/pytest && .venv/bin/ruff check .
```

Licensed under Apache-2.0.
