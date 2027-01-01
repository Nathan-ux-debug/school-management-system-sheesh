---
id: ADR-003
title: "Campus Notification Model with Global Unread Context Processor"
status: accepted
date: 2026-12-31
superseded_by: null
issues: []
scope:
  - campus/models.py
  - campus/services.py
  - campus/context_processors.py
---

# ADR-003: Campus Notification Model with Global Unread Context Processor

## Context
Multiple portals needed a unified in-app notification center and a live unread badge count in the global navigation bar across all templates without duplicating query logic in every view.

## Options Considered
1. **Per-view unread count queries:** Compute unread counts in individual view functions or a custom mixin. Rejected because every rendered template with the shared navbar would need explicit context injection.
2. **Central `Notification` model in `campus` + template context processor:** Store user-targeted notifications in `campus.models.Notification`, expose creation helpers (`notify_user`, `notify_users`) in `campus/services.py`, and inject `unread_notifications_count` globally via `campus.context_processors.unread_notifications`.

## Decision
Place the `Notification` model (with composite index on `['recipient', 'is_read', '-created_at']`) and `notify_user` / `notify_users` helpers in `campus`, and register `campus.context_processors.unread_notifications` to provide `unread_notifications_count` for authenticated users on every template render.

## Consequences
- **Positive:** Any app can dispatch typed notifications (`general`, `academic`, `enrollment`, `finance`, `clinic`, `maintenance`, `announcement`) via `campus.services`, and the navbar badge stays consistent everywhere.
- **Negative / Risks:** Executes one indexed `COUNT(*)` query per authenticated HTML request; if traffic scales significantly, the count may need short-lived per-user caching.

## Verification & Links
- **Code / Contracts:** `campus/models.py` (`Notification`), `campus/services.py` (`notify_user`, `notify_users`), `campus/context_processors.py` (`unread_notifications`)
- **Tests:** `campus/tests.py`
- **Tracker:** none
