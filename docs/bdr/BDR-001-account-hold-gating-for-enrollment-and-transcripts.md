---
id: BDR-001
title: "Account Holds Independently Gate Self-Enrollment and Transcript CSV Export"
status: accepted
date: 2026-12-31
superseded_by: null
issues: []
scope:
  - finance/services.py
  - enrollment/services.py
  - grading/views.py
---

# BDR-001: Account Holds Independently Gate Self-Enrollment and Transcript CSV Export

## Business Context
The institution needs to enforce financial, library, or disciplinary holds (`AccountHold`) with granular operational impact—blocking self-service course enrollment, blocking official transcript export, or both—while still allowing authorized Registrar overrides during enrollment.

## Agreed Rule
1. Active `AccountHold` records (`is_active=True`) evaluate `blocks_enrollment` and `blocks_grades` independently via `has_enrollment_hold(student)` and `has_grades_hold(student)`.
2. When `has_enrollment_hold(student)` returns `True`, `check_enrollment_eligibility` and `enroll_student(..., override=False)` reject self-enrollment with the active hold reason.
3. When `has_grades_hold(student)` returns `True`, `student_grades` displays an active hold banner and blocks `?export=csv` transcript downloads, redirecting back to `student_grades` with an error message.

## Exceptions & Edge Cases
- **Registrar override:** `enroll_student(student, section, override=True)` sets `check_holds=not override`, allowing Registrar-driven enrollment to bypass an active enrollment hold.
- **Resolved holds:** Once `resolve_hold(hold, resolved_by=...)` sets `is_active=False`, neither `has_enrollment_hold` nor `has_grades_hold` blocks the student.
- **Independent flags:** A hold with `blocks_grades=True` and `blocks_enrollment=False` blocks transcript CSV export without blocking enrollment, and vice versa.

## Executable Proof (BDD)
- **Behavioral Test(s):** `finance/tests.py` (`FinancialHoldEnforcementTests.test_enrollment_hold_blocks_self_enrollment_unless_overridden`, `FinancialHoldEnforcementTests.test_grades_hold_shows_banner_and_blocks_transcript_csv`, `FinanceServicesAndModelsTests.test_account_hold_checks`)
- **Tracker:** none
