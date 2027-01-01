---
id: ADR-001
title: "Finance App Owns Tuition Billing, Payments, and Holds via Service Functions"
status: accepted
date: 2026-12-31
superseded_by: null
issues: []
scope:
  - finance/models.py
  - finance/services.py
  - enrollment/services.py
  - grading/views.py
---

# ADR-001: Finance App Owns Tuition Billing, Payments, and Holds via Service Functions

## Context
Tuition fee schedules, student term invoices, payment recording, and financial account holds needed to be introduced without coupling `enrollment` or `grading` directly to `finance` ORM internals and query logic.

## Options Considered
1. **Inline finance queries in `enrollment` and `grading`:** Directly query `AccountHold` and `StudentInvoice` from enrollment services and grading views. Rejected because it scatters hold-resolution rules and balance calculations across multiple apps.
2. **Dedicated `finance` app with explicit service functions:** Centralize `FeeSchedule`, `StudentInvoice`, `Payment`, and `AccountHold` in `finance/models.py` and expose `has_enrollment_hold`, `has_grades_hold`, `generate_term_invoice`, `record_payment`, and `resolve_hold` in `finance/services.py`.

## Decision
Isolate all billing, payment, and hold persistence in `finance/models.py` and expose a narrow service boundary in `finance/services.py` (`has_enrollment_hold`, `has_grades_hold`, `generate_term_invoice`, `record_payment`, `resolve_hold`). Cross-app consumers (`enrollment/services.py` and `grading/views.py`) import only these service functions rather than querying `AccountHold` directly.

## Consequences
- **Positive:** Hold evaluation rules, unit-based tuition calculation, and transactional payment/invoice status updates live in one place and are easy to test in isolation.
- **Negative / Risks:** `finance/services.py` imports `enrollment.models.Enrollment` to aggregate enrolled units, so `finance` retains a one-way model dependency on `enrollment`.

## Verification & Links
- **Code / Contracts:** `finance/models.py`, `finance/services.py`, `enrollment/services.py`, `grading/views.py`
- **Tests:** `finance/tests.py` (`FinanceServicesAndModelsTests`, `FinancialHoldEnforcementTests`)
- **Tracker:** none
