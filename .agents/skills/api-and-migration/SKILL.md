---
name: api-and-migration
description: >-
  Use when adding or changing backend HTTP routes, Pydantic schemas, SQLAlchemy
  models, SQLite/Alembic migrations, or syncing frontend domain APIs, shared
  types, and offline mocks in this repository.
---

# API and Migration Checklist

Follow this sequence whenever changing backend HTTP endpoints, request/response schemas, or SQLite tables so route snapshots, session-kind isolation, docs, and frontend clients stay aligned.

## 1. ORM Models and Alembic Migrations (if schema changes)

1. Update the domain model under `app-backend/core/models/` and keep `core/models/__init__.py` exporting every table without import-time config or database I/O side effects.
2. Inspect the latest revision in `app-backend/alembic/versions/` and add a single linear migration from the current `head` (never branch the chain or reset databases instead of migrating):
   - When rebuilding legacy tables, disable foreign keys outside the transaction, run table rebuild + version bump inside `BEGIN IMMEDIATE`, run `PRAGMA foreign_key_check` before commit, and restore foreign keys on exit.
   - Reject lossy downgrades in `downgrade()` when group sessions, candidate snapshots, or irreversible data exist.
3. Add or update an upgrade/downgrade regression in `app-backend/tests/infrastructure/test_*_migration.py`.

## 2. Backend Routes, Schemas, and Session-Kind Isolation

1. Update request schemas in `app-backend/schemas.py`. If extending `SettingsUpdate`, check `routers/utils.py::get_settings` and config validation boundaries.
2. Enforce single-chat vs. group-chat isolation:
   - Mount single-chat endpoints on `SessionAPIRouter` and group-chat endpoints on `GroupSessionAPIRouter`.
   - Decorate any new public service function or class method accepting `db` plus standard resource IDs with `@group_session_operation` or `@session_kind_agnostic("<reason>")`.
   - Preserve deletion conventions: character, session, message, and lorebook deletions expose both `DELETE` and `POST .../delete`; single-chat memory deletion is `DELETE` only; group local memory deletion is `POST .../delete`.

## 3. Route Snapshot and API Documentation

1. Update `app-backend/tests/fixtures/http_routes.json` whenever routes are added or removed.
2. Update [API_TABLE.md](../../../API_TABLE.md) and the matching domain contract under `docs/api/` (see [API maintenance guide](../../../docs/api/README.md)):
   - Every JSON-body endpoint must have a `<!-- request-example: METHOD /path -->` marker immediately followed by valid JSON (no comments, trailing commas, or ellipses).
   - Keep response JSON examples, status codes, and field notes matched 1:1 with the actual router/service return values.
   - If you add a new domain API doc file, register it in `app-backend/scripts/api_documentation.py::DOMAIN_DOCUMENTS`.

## 4. Frontend APIs, Types, and Mock Boundaries

1. Update the domain module in `app-frontend/src/api/`, shared types in `app-frontend/src/types/`, and callers (import directly from domain modules and `types/`).
2. Keep `app-frontend/src/api/mock/` consistent: unsupported backend writes or generation flows must fail explicitly rather than faking success. Update [app-frontend/src/api/README.md](../../../app-frontend/src/api/README.md) when adding or removing modules.

## 5. Required Verification

Run checks in the corresponding component directory (use `.\venv\Scripts\python.exe` on Windows if the venv isn't activated):

1. **Backend API & boundary regressions** (`app-backend/`):
   - `python -m tests --group api --pattern test_api_documentation.py`
   - `python -m tests --group api --pattern test_session_access_architecture.py`
   - `python -m tests --group api --pattern test_router_service_boundaries.py`
   - Run relevant `infrastructure/test_*_migration.py` for schema changes (run full `python -m tests` if shared infrastructure or startup wiring changed).
2. **Frontend checks** (`app-frontend/`):
   - `npm test` and `npm run type-check`.
   - Run `npm run build:h5`, `npx --no-install uni build -p app-plus`, and `npm run build:mp-weixin` when cross-platform networking, streaming, or shared UI changed.
3. **Markdown links** (repo root):
   - `python tools/check_docs.py` (must report `0` errors).
