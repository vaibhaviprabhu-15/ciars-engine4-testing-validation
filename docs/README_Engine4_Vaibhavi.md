# Engine 4 — Testing & Validation (Software Engineering & SDLC)

**Owner:** Vaibhavi (Member 4)  
**Project:** CIARS (SCIRAS) — Smart College Infrastructure & Resource Allocation System  
**Course Evaluation:** KLE Technological University — Mini Project (Gates 0–4 / Reviews 01–05)  
**Engine Goal:** Maintain the automated test suite, Test Table, Defect Log, Root Cause Notes, Git version-control discipline, and Final Report.

---

## 1. Owned Files & Responsibilities

| Artifact | Location | Purpose |
| :--- | :--- | :--- |
| **Test Harness** | `tests/helpers.py` | Isolated SQLite `:memory:` app setup & clean `tearDown` (`db.drop_all()` + `db.engine.dispose()`) |
| **Infrastructure Tests** | `tests/test_infrastructure.py` (10 tests) | Department reference guard, live availability, equipment stock caps, maintenance state machine |
| **Allocation & Ranking Tests** | `tests/test_allocations.py` (13 tests) | Eligibility filters, 50/30/20 weights, custom weights, multi-factor signals, near-miss fallback, 2-step approval, MRR, global search scoping |
| **Faculty & Auth Tests** | `tests/test_faculty_portal.py` (15 tests) | Role redirects, `403` RBAC, open-redirect guard, space/equipment requests, notifications, password change, logout session replay block |
| **Academic Foundation Tests** | `tests/test_academic_foundation.py` (8 tests) | Year/term date containment, program/group/subject constraints, working days, web CRUD |
| **Timetable Tests** | `tests/test_timetable.py` (28 tests) | 4-way clash detection, optimistic concurrency `version`, `Cancelled`/`Replacement`/`Additional` exceptions, cross-module clash block, CSV & JSON APIs |
| **Dashboard, User & Student Tests** | `tests/test_dashboards_and_users.py` (5 tests) | Coordinator/Maintenance/Viewer/Student dashboards, staff CRUD, `seed-demo` idempotency, compare & search routes |

**Total Automated Test Suite:** **79 tests** (`python -m unittest discover -s tests -v` → `79/79 OK`).

---

## 2. Sample Test Table (Summary by Module)

| Test ID Range | Module | Key Scenarios Verified | Expected | Status |
| :--- | :--- | :--- | :--- | :--- |
| `INF-01` to `INF-10` | Infrastructure | Delete referenced dept blocked; qty `< assigned` blocked; `Resolved` requires resolution details | Pass | Verified (`10/10`) |
| `ALC-01` to `ALC-13` | Search & Ranking | Exact 50/30/20 math; custom weights normalize to 100; 0-match fallback; `Confirmation blocked` on live issue; MRR = `0.75`; role-scoped global search | Pass | Verified (`13/13`) |
| `FAC-01` to `FAC-15` | Auth & Faculty | External `next=` rejected; Student/Faculty `403` on admin routes; pre-logout cookie replay blocked (`302 /login`) | Pass | Verified (`15/15`) |
| `ACD-01` to `ACD-08` | Academic Setup | Term outside year rejected; duplicate cohort rejected; invalid working hours blocked | Pass | Verified (`8/8`) |
| `TT-01` to `TT-28` | Timetable | Facility/group/faculty/booking clash blocked; stale `version` edit rejected; `Cancelled` frees single date; moved `Replacement` updates date | Pass | Verified (`28/28`) |
| `DSH-01` to `DSH-05` | Dashboards & Student | All 6 role dashboards render; Student sees `BCA-S5-A`, lecturers & exceptions, gets `403` on `/users/` | Pass | Verified (`5/5`) |

---

## 3. Defect Log & Root Cause Notes

| Defect ID | Symptom Observed | Root Cause | Resolution & Verification |
| :--- | :--- | :--- | :--- |
| **DEF-01** | `ResourceWarning: unclosed database` during `unittest` teardown | SQLAlchemy pooled SQLite connection remained open after `db.drop_all()` | Added `db.engine.dispose()` in `tests/helpers.py` `tearDown()`; re-ran suite cleanly |
| **DEF-02** | Browser Back button / replayed cookie could view cached page after clicking Log out | Standard `logout_user()` only popped client session key without server token rotation or `no-store` cache headers | Added `User.session_version` rotation on `POST /logout`, `enforce_session_version` hook, and `Cache-Control: no-store` in `app/__init__.py`; verified by `test_15_logout_kills_session_and_prevents_replay` |
| **DEF-03** | Updated HTML templates/CSS not appearing until server restart | Flask run without `--debug` cached compiled Jinja2 templates in memory | Started dev server with `--debug --no-reload` and documented `Ctrl+F5` hard refresh |
| **DEF-04** | Unread notification highlight row looked washed out in dark Crimson Noir theme | Hardcoded inline light hex background (`#f0f7ff`) in `notifications/index.html` | Replaced with translucent crimson tint `rgba(197, 3, 55, 0.16)` |

---

## 4. Gate-by-Gate Commit Plan (Individual Git Repository)

1. **Gate 0 / Review 01**: SDLC workflow plan, `.gitignore`, Git branching/commit conventions, initial Test Plan template.
2. **Gate 1 / Review 02**: `tests/helpers.py` + `test_infrastructure.py` (10 tests) + Test Table v1.
3. **Gate 2 / Review 03**: `test_allocations.py` (13 tests) + `test_faculty_portal.py` (15 tests) + Defect Log (`DEF-01`, `DEF-02`).
4. **Gate 3 / Review 04**: `test_academic_foundation.py` (8 tests), `test_timetable.py` (28 tests), `test_dashboards_and_users.py` (5 tests) + Root Cause Notes.
5. **Gate 4 / Review 05**: Full 79-test regression run (`79/79 OK`), complete Test Table, Defect Closure Report, and Final SDLC Report.

---

## 5. How to Explain & Demo in Viva

- **Key Message**: *"Every module is backed by automated `unittest` cases running against an isolated in-memory database, plus a tracked Defect Log and Root Cause Analysis covering concurrency, session security, and UI regressions."*
- **Live Demo Proof**: Run `c:\MINI_project\.venv\Scripts\python.exe -m unittest discover -s tests -v` live during review to show all **79 tests passing**, then walk through `DEF-01`–`DEF-04` and how each bug was traced and fixed.
