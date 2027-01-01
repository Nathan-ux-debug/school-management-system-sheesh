# Decision Index (`docs/adr/INDEX.md`)

> Valid statuses: `proposed` | `accepted` | `superseded` | `refuted` | `deprecated` | `stale`

| ID | File | Short Description | Status | Superseded By | Issues / Scope |
| :--- | :--- | :--- | :--- | :--- | :--- |
| ADR-001 | [ADR-001-finance-app-decoupled-billing-and-holds.md](./ADR-001-finance-app-decoupled-billing-and-holds.md) | Finance app owns tuition billing, payments, and holds with service functions for cross-app decoupling | `accepted` | — | `finance/`, `enrollment/`, `grading/` |
| ADR-002 | [ADR-002-additive-schedule-slots-and-terms.md](./ADR-002-additive-schedule-slots-and-terms.md) | Additive `SectionScheduleSlot`, `AcademicTerm`, and `Room` models preserve legacy `Section.schedule` text | `accepted` | — | `enrollment/` |
| ADR-003 | [ADR-003-campus-notifications-and-unread-context-processor.md](./ADR-003-campus-notifications-and-unread-context-processor.md) | `Notification` model in `campus` with `unread_notifications` context processor provides global navbar unread counts | `accepted` | — | `campus/` |
| ADR-004 | [ADR-004-decoupled-assessment-fk-gradebook-sync.md](./ADR-004-decoupled-assessment-fk-gradebook-sync.md) | Optional nullable `assessment` FK on `Assignment` and `Exam` keeps LMS/Exams decoupled while syncing `grading.Grade` | `accepted` | — | `grading/`, `learninghub/`, `exams/` |
| ADR-005 | [ADR-005-fail-closed-prod-settings-and-render-blueprint.md](./ADR-005-fail-closed-prod-settings-and-render-blueprint.md) | Fail-closed `SECRET_KEY` and `DEBUG=False` defaults with Render proxy SSL header, `/healthz/` probe, and artifact cleanup | `accepted` | — | `school_system/`, `render.yaml`, `build.sh`, `.gitignore` |
