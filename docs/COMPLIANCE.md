# Spark — Privacy, Safety & Compliance Posture

Privacy and safety are **product architecture**, present from v1 — not a legal
afterthought. This document maps the brief's risk guidance to concrete mechanisms.

## 1. Privacy by design
| Principle | Mechanism in code |
|-----------|-------------------|
| Local-first storage | All personal data in a local SQLite file (`data/spark.db`). |
| Purpose limitation | Each category has a stated `purpose`; reads are scoped to it. |
| Consent-gated reads | `compliance/privacy.guarded_read` blocks sensitive categories without consent. |
| Data minimisation | Only fields needed for briefing/logging are stored. |
| Auditability | Every sensitive read/write/purge appends to `audit_log`. |
| Right to erasure | `privacy.erase_category` purges a category and logs the purge. |

Sensitive, consent-gated categories: **mail, calendar, health, finance,
psychometrics, location**. Frameworks considered: **GDPR Art.5** (lawfulness,
fairness, transparency, purpose limitation, minimisation), **India DPDP Act 2023 +
2025 rules**, **Google Workspace Limited Use**, **Health Connect** permission
sensitivity.

## 2. Finance safety
* Default mode is **planning / education / scenario analysis** (`finance_agent`,
  `finance/calculators`).
* **Active trading is a separate, explicitly high-risk bucket.**
  `guardrails.classify_finance_action` routes any trading-flavoured request there and
  refuses to present it as a safe baseline.
* Every finance output carries `guardrails.FINANCE_DISCLAIMER`: educational &
  illustrative only; projections assume a fixed rate and are **not predictions**;
  market returns are not fixed or predictable.
* No broker connectivity / trade execution in the MVP — that would be a separate,
  regulated workstream.

## 3. Health safety
* Image-based nutrition is treated as a hard estimation problem (segmentation /
  classification / portion estimation). Outputs **always show confidence** and remain
  **editable** (`health_logs.editable`, confidence flags, "review" badges).
* The agent supports **awareness, not diagnosis**; `guardrails.HEALTH_DISCLAIMER` is
  attached to every health surface.
* Low well-being → gentler routines, not "optimise harder" (`routine_agent`,
  `health_agent`).

## 4. Human-in-the-loop on outward actions
Anything that sends, spends, or schedules (`send_email`, `calendar_block`,
`finance_action`, `health_advice`) is queued in `approvals` and only acted on after an
explicit Approve. In this prototype, post-approval execution is **simulated**; wiring a
real provider is a localized change in the approval-resolution handler.

## 5. Psychometrics
* Short, **opt-in**, framed as *preference modelling, not diagnosis*.
* Instruments kept distinct so risk tolerance is never conflated with time horizon or
  cash-flow needs (the CFA caution).
* The well-being module is optional, clearly labelled, and **erasable** in one click.
