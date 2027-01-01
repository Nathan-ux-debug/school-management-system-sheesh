---
id: ADR-002
title: "Additive Schedule Slots, Academic Terms, and Rooms Preserve Legacy Section Schedule Text"
status: accepted
date: 2026-12-31
superseded_by: null
issues: []
scope:
  - enrollment/models.py
  - enrollment/services.py
---

# ADR-002: Additive Schedule Slots, Academic Terms, and Rooms Preserve Legacy Section Schedule Text

## Context
Existing sections store schedule and room information in free-text `Section.schedule` and `Section.room` fields alongside `school_year` and `semester`. Automated conflict detection for rooms, teachers, and student enrollments required structured time slots without breaking existing views, fixtures, or migrations that rely on the legacy fields.

## Options Considered
1. **Replace `Section.schedule` and `Section.room` immediately:** Drop free-text columns and require structured slots everywhere. Rejected because existing templates, seed data, and legacy section records depend on the text fields.
2. **Additive relational models alongside legacy fields:** Add `AcademicTerm`, `Room`, and `SectionScheduleSlot` in `enrollment/models.py` (with nullable `Section.term` FK) while keeping `Section.schedule`, `Section.room`, `Section.school_year`, and `Section.semester` intact.

## Decision
Introduce `AcademicTerm`, `Room`, and `SectionScheduleSlot` as additive models in `enrollment/models.py`. `SectionScheduleSlot.clean()` enforces time ordering as well as room and teacher conflict detection within the same term, while `slots_overlap` and `find_student_schedule_conflict` in `enrollment/services.py` prevent overlapping student enrollments during `check_enrollment_eligibility`.

## Consequences
- **Positive:** Zero-downtime schema evolution; legacy `Section.schedule` displays continue working while sections with `SectionScheduleSlot` records gain full room, teacher, and student conflict detection.
- **Negative / Risks:** Dual representation means `Section.schedule` text can drift from `SectionScheduleSlot` rows if edited independently, and conflict detection only applies to sections that have `SectionScheduleSlot` records.

## Verification & Links
- **Code / Contracts:** `enrollment/models.py` (`AcademicTerm`, `Room`, `Section`, `SectionScheduleSlot`), `enrollment/services.py` (`slots_overlap`, `find_student_schedule_conflict`, `check_enrollment_eligibility`)
- **Tests:** `enrollment/tests.py`
- **Tracker:** none
