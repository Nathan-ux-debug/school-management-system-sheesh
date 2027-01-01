---
id: BDR-002
title: "Guardians Access Only Explicitly Linked Active Students Gated by Per-Domain Flags"
status: accepted
date: 2026-12-31
superseded_by: null
issues: []
scope:
  - accounts/models.py
  - accounts/views.py
---

# BDR-002: Guardians Access Only Explicitly Linked Active Students Gated by Per-Domain Flags

## Business Context
Parents and guardians require portal visibility into their dependents' academic progress, attendance, and financial standing, but student privacy rules require strict scoping to explicitly linked active students and fine-grained per-domain permission toggles.

## Agreed Rule
1. A guardian user must have an active `GuardianProfile` (`is_active=True`) to access `guardian_dashboard` and `guardian_child_detail`.
2. Guardians can view only students explicitly linked via `GuardianProfile.students` (M2M) whose `StudentProfile.is_active` is `True`. Attempting to access an unlinked or inactive student redirects to `guardian_dashboard` with a permission warning.
3. Domain data visibility is independently gated by `can_view_grades`, `can_view_attendance`, and `can_view_finance`: when a flag is `False`, the corresponding GPA/grades, attendance stats/records, or finance data is withheld (`None` / empty queryset).

## Exceptions & Edge Cases
- **Missing or inactive `GuardianProfile`:** `guardian_dashboard` and `guardian_child_detail` redirect the user to `profile_settings` with a warning to contact the Registrar.
- **Unlinked student ID:** Requesting `guardian_child_detail` for a `student_id` not in `guardian_profile.students.filter(is_active=True)` is denied and redirects to `guardian_dashboard`.

## Executable Proof (BDD)
- **Behavioral Test(s):** `accounts/tests.py` (`GuardianPortalTests.test_guardian_login_and_dashboard_redirect`, `GuardianPortalTests.test_guardian_child_detail_linked_vs_unlinked`, `GuardianPortalTests.test_guardian_visibility_flags_and_missing_profile`)
- **Tracker:** none
