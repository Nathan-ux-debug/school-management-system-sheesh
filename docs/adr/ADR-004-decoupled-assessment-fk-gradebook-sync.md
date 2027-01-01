---
id: ADR-004
title: "Optional Nullable Assessment FK Keeps LMS and Exams Decoupled While Auto-Syncing Grades"
status: accepted
date: 2026-12-31
superseded_by: null
issues: []
scope:
  - grading/services.py
  - learninghub/models.py
  - exams/models.py
---

# ADR-004: Optional Nullable Assessment FK Keeps LMS and Exams Decoupled While Auto-Syncing Grades

## Context
Scores recorded in `learninghub.Assignment` and `exams.Exam` needed to flow into `grading.Grade` automatically when linked to a gradebook assessment, without forcing every assignment or exam to have a `grading.Assessment` or requiring identical `max_points`.

## Options Considered
1. **Mandatory link to `grading.Assessment`:** Require every `Assignment` and `Exam` to reference an `Assessment`. Rejected because ungraded practice activities and standalone quizzes should work without a pre-configured grading system.
2. **Optional nullable `assessment` FK + proportional sync service:** Add a nullable `assessment` `ForeignKey('grading.Assessment', on_delete=models.SET_NULL, null=True, blank=True)` on both `learninghub.Assignment` and `exams.Exam`, and delegate score scaling and upserting to `grading.services.sync_score_to_gradebook`.

## Decision
Keep `learninghub.Assignment.assessment` and `exams.Exam.assessment` optional and nullable (`on_delete=models.SET_NULL`). When present, `sync_score_to_gradebook` proportionally scales `(score / max_points) * assessment.max_points` (rounded `ROUND_HALF_UP` to 2 decimal places, floored at `0.00`) and upserts the student's `grading.Grade` for their non-dropped `Enrollment`.

## Consequences
- **Positive:** `learninghub` and `exams` remain usable standalone, deleting a gradebook `Assessment` does not cascade-delete assignments or exams, and differing point scales between LMS/Exam items and gradebook assessments are normalized automatically.
- **Negative / Risks:** If an assignment or exam is graded before `assessment` is linked, retroactive sync does not happen automatically until the score is re-saved or re-synced.

## Verification & Links
- **Code / Contracts:** `learninghub/models.py` (`Assignment.assessment`), `exams/models.py` (`Exam.assessment`), `grading/services.py` (`sync_score_to_gradebook`)
- **Tests:** `learninghub/tests.py`, `exams/tests.py`, `grading/tests.py`
- **Tracker:** none
