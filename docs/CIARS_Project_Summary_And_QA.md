# CIARS (SCIRAS) — Complete Work Summary, Technical Reference, Testing & Viva Q&A Guide

**Project:** Smart College Infrastructure & Resource Allocation System (**CIARS / SCIRAS**)  
**Workspace:** `c:\MINI_project`  
**Entry Point:** `run.py` (`app = create_app()`)  
**Course Evaluation:** Mini Project (Gates 0–4 / Reviews 01–05)  
**Team Division:**  
- **Engine 1 (Data & Integrity — DBMS):** Shalina  
- **Engine 2 (Logic & Rule — Data Structures & Programming):** Niyati  
- **Engine 3 (Interface & Access — Web Technologies):** Misbah  
- **Engine 4 (Testing & Validation — Software Engineering & SDLC):** Vaibhavi  

---

## 1. Summary of All Work Completed

1. **Complete Application Built from Handoff (`c:\MINI_project`)**
   - **25 SQLAlchemy relational tables** across `app/models/`, additive schema migrations (`app/migrations/__init__.py`), and CLI commands (`init-ciars`, `add-ciars-user`, `reset-ciars-admin`, `upgrade-*`, `seed-demo`).
   - **Constraint-Based Search & Weighted Ranking Pipeline** (`app/services/allocation.py`):
     - `facility_eligibility()`: filters active facilities/departments, `Operational` status, zero open maintenance tickets, facility type, capacity, accessibility, healthy assigned equipment, confirmed bookings, and live timetable occurrences, returning explicit exclusion reasons.
     - `score_facility()`: weighted `0–100` scoring (`Equipment 50%`, `Capacity Fit 30%`, `Building 20%`), ranking presets (`balanced`, `capacity_fit`, `building_first`, `equipment_first`, `accessibility_first`), custom normalized weight sliders, optional multi-factor quality signals, and alphabetical tie-breaker.
     - Near-miss & time-shift fallback (`±30` to `±120` min shifts + relaxed constraints) when `0` exact matches exist.
     - Side-by-side comparison (`/allocations/compare`), role-scoped global keyword search (`/search`), and Search Quality Analytics (`SearchLog` tracking MRR, Top-1 hit rate, average selection rank, and zero-result rate).
   - **Two-Step Approval Workflow & Audit Trail**: `Approve` → `Confirm` (with MySQL `READ COMMITTED` + `FOR UPDATE` locking and live re-validation), `Confirmation blocked` logging/notification, `select_alternative`, `replace_alternative`, `reject_request`, `cancel_request`, `cancel_allocation`, and `AllocationDecision` history.
   - **Academic Foundation & Timetable Scheduling** (`app/services/academic_foundation.py`, `app/services/timetable.py`, `app/routes/academic.py`, `app/routes/timetable.py`):
     - Full CRUD web UI (`/academic/`) for Academic Years, Terms, Programs, Student Groups, Subjects, and Working Days.
     - Weekly visual grid (`08:00–17:45` with `10:00–10:15` break strip) and daily view, 4-way clash detection (facility, faculty, student group, confirmed bookings), optimistic concurrency (`version`), dated exceptions (`Cancelled`, `Replacement` with optional `replacement_date`, `Additional`), CSV export (`/timetable/export.csv`), and JSON dependent dropdown endpoints.
   - **Infrastructure, Maintenance & Notifications**:
     - Departments, Facilities, Equipment inventory/assignment (`FacilityEquipment`), Maintenance state machine (`Reported` → `In Progress` → `Resolved` → `Closed` with `estimated_cost`, `actual_cost`, `vendor`), and per-user Notifications Inbox (`/notifications/`).
   - **Real Role-Specific Dashboards**: Administrator, Coordinator, Maintenance/Finance Staff, Management Viewer, Faculty Portal, and Student Dashboard.

2. **5th Semester BCA Division A Timetable (2026–27) Integrated (`app/services/seed.py`)**
   - **Cohort**: Department `BCA`, Program `BCA` (`Bachelor of Computer Applications`), Student Group `BCA-S5-A` (Semester 5, Division A), period `2026-09-07` to `2026-12-29` inside `ODD-2026`.
   - **Classrooms**: `LHC301` (`LHC-301 Lecture Hall`, Cap 75) and `LHC207` (`LHC-207 BDA Lab`, Cap 70).
   - **Courses & Faculty Accounts**:
     - `26EBCC301` — Big Data Analytics (`Asst.Prof. Neha Banahattimath`)
     - `26EBCC302` — Cloud Computing (`Asst.Prof. Megha Hooli`)
     - `26EBCC303` — Cyber Security (`Asst.Prof. Hemalatha P`)
     - `26EBCE301` — Deep Learning (`Asst.Prof. Rashmi Hiremath`)
     - `26EBCC304` — Gen-AI (`Asst.Prof. Anusha Hiremath`, `Asst.Prof. Lalita Ekalaspur`)
     - `26EBCE306` — Advance Java Programming (`Asst.Prof. Pavan Vadavi`)
     - `26EBCP301` — Mini Project (`Asst.Prof. Shivayogi Hubblikar`, `Asst.Prof. Sanju S`)
     - `23EHSH301` — Industry Readiness and Leadership Skills (`HRT Faculty`)
   - Seeded all **22 weekly BCA slots** (Mon–Sat) plus a sample `Additional` workshop exception (`23EHSH301`).

3. **UI Overhaul — Crimson Noir Glassmorphic Sidebar (`base.html`, `ciars.css`, `ciars.js`, `login.html`)**
   - Removed `"Theme 2"` branding from UI templates (`base.html`, `availability.html`, `administrator.html`, `management.html`).
   - Built a dark glassmorphic sidebar layout using `#02060E` (obsidian noir) and `#C50337` (crimson) with `Inter` and `Plus Jakarta Sans` fonts, glowing active pills, color-coded timetable cards (`tt-c0`–`tt-c5`), score progress bars, and responsive mobile drawer.

4. **Strict Session Termination on Logout (`user.py`, `auth.py`, `app/__init__.py`)**
   - Added `User.session_version` stored in `session["session_version"]` on login.
   - `POST /logout` increments `user.session_version`, calls `logout_user()`, clears `session`, deletes `session` & `remember_token` cookies, validates `enforce_session_version` on every request, and sets `Cache-Control: no-store, no-cache, must-revalidate, max-age=0` on dynamic routes so browser Back navigation cannot reopen signed-out pages.

5. **Student Dashboard & Profile (`/student/`, `student_profile.py`, `student.py`)**
   - Added `ROLE_STUDENT` (`Student`) and `StudentProfile` (`roll_number`, `program_id`, `student_group_id`).
   - Displays today's schedule, cancelled class alerts, timetable changes/exceptions (`Cancelled`, `Replacement`, `Additional`), subject-to-lecturer assignments (name, designation, email, room, weekly slots), weekly timetable grid, and CSV export.
   - Enforces read-only student access (returns `403` on admin/request-submission routes; hides private `AllocationRequest` records from global search).

6. **Documentation & Verification**
   - Created `.gitignore` and 4 individual Engine READMEs (`docs/README_Engine1_Shalina.md` through `docs/README_Engine4_Vaibhavi.md`).
   - Verified with **`python -m unittest discover -s tests -v`**: **79 tests passed (`OK`)** across all 6 test files (`test_academic_foundation.py`, `test_allocations.py`, `test_dashboards_and_users.py`, `test_faculty_portal.py`, `test_infrastructure.py`, `test_timetable.py`).

---

## 2. Technologies Used

| Layer | Technology / Package | Purpose |
| :--- | :--- | :--- |
| **Language** | Python 3.13.7 | Backend services, models, CLI, and automated tests |
| **Web Framework** | `Flask==3.1.1` | App factory (`create_app`), Blueprints, Jinja2 rendering, CLI |
| **ORM & Database** | `SQLAlchemy==2.0.40`, `Flask-SQLAlchemy==3.1.1` | 25 relational models, constraints, transactions, `FOR UPDATE` locking |
| **Database Drivers** | `PyMySQL==1.1.1`, `cryptography==44.0.2`, SQLite (`sqlite3`) | MySQL (`READ COMMITTED`) target DB; SQLite for local dev & `:memory:` tests |
| **Auth & Security** | `Flask-Login==0.6.3`, `Werkzeug==3.1.3` | Salted password hashing, login session management, `session_version` revocation |
| **Forms & CSRF** | `Flask-WTF==1.2.2`, `WTForms==3.2.1`, `email-validator==2.2.0` | Global `CSRFProtect` and server-side form validation |
| **Environment** | `python-dotenv==1.1.0` | Loads `.env` configuration (`SECRET_KEY`, `DB_*`) |
| **Frontend** | HTML5, Jinja2, CSS3, Vanilla JS | Crimson Noir sidebar UI, score bars, dynamic rows, dependent dropdowns |
| **Testing** | Python `unittest` | 79 isolated in-memory unit and integration tests |

---

## 3. Demo Credentials & Seeded Data Quick Reference

### Demo Login Accounts
| Role | Email | Password | Dashboard Route |
| :--- | :--- | :--- | :--- |
| **Administrator** | `admin@ciars.edu` | `AdminPass1234!` | `/dashboard/administrator` |
| **Coordinator** | `coordinator@ciars.edu` | `CoordPass1234!` | `/dashboard/coordinator` |
| **Maintenance / Finance** | `maintenance@ciars.edu` | `MaintPass1234!` | `/dashboard/maintenance` |
| **Management Viewer** | `viewer@ciars.edu` | `ViewerPass1234!` | `/dashboard/management` |
| **Student (BCA 5A)** | `student@ciars.edu` | `Student123!` | `/student/` |
| **BCA Faculty (Sample)** | `neha.banahattimath@ciars.edu` | `Faculty123!` | `/faculty/` |
| *(Other BCA Faculty)* | `megha.hooli@ciars.edu`, `hemalatha.p@ciars.edu`, `rashmi.hiremath@ciars.edu`, `anusha.hiremath@ciars.edu`, `lalita.ekalaspur@ciars.edu`, `pavan.vadavi@ciars.edu`, `shivayogi.hubblikar@ciars.edu`, `sanju.s@ciars.edu`, `hrt@ciars.edu` | `Faculty123!` | `/faculty/` |
| *(CSE / ECE Faculty)* | `sharma@ciars.edu`, `patel@ciars.edu`, `nair@ciars.edu` | `Faculty123!` | `/faculty/` |

### Seeded Counts (`flask --app run.py seed-demo`)
- **6 Departments**: `CSE`, `ECE`, `ME`, `CIVIL`, `ADMIN`, `BCA`
- **10 Facilities**: `LHC301`, `LHC207`, `CSE-LH1`, `CSE-LH2`, `CSE-LH3`, `CSE-LAB1`, `CSE-SEM1`, `ECE-LH1`, `ECE-LAB1` (`Under Maintenance`), `CENT-AUD`
- **4 Equipment Types**: `EQ-PROJ`, `EQ-MIC`, `EQ-SMART`, `EQ-PC`
- **18 Users**, **24 Timetable Entries**, **1 Additional Workshop Exception**, **Sample Requests & SearchLog**

---

## 4. Step-by-Step Testing & Live Demo Guide

### Running Locally
```powershell
c:\MINI_project\.venv\Scripts\flask.exe --app c:\MINI_project\run.py --debug run --host 127.0.0.1 --port 5000 --no-reload
```
Open **http://127.0.0.1:5000** in your browser.

### Core Demo Walkthrough (5 Minutes)
1. **Login & Admin Overview**: Sign in as `admin@ciars.edu` / `AdminPass1234!` → inspect KPIs and Search & Ranking Quality metrics on `/dashboard/administrator`.
2. **5th Sem BCA Timetable & Student Dashboard**:
   - Open **Timetable** (`/timetable/`) → filter `Program = BCA`, `Student Group = BCA-S5-A`, `Date = 2026-12-15`.
   - Open **Student View** (`/student/`, or log in as `student@ciars.edu` / `Student123!`) → show today's classes, assigned lecturers per subject, and timetable changes/exceptions.
   - Verify RBAC: as Student, visiting `/users/` or `/allocations/requests/new` returns **403 Forbidden**.
3. **Smart Search, Filtering & Weighted Ranking (`/allocations/availability`)**:
   - Search `Date: 2026-12-16`, `14:00–16:00`, `60` attendees, `Lecture Hall`, `Preferred Building: Academic Block A`, `EQ-PROJ (Qty 1)`.
   - Show **`LHC301`** in **Excluded Facilities** (Mini Project timetable clash) and show right-sized rooms outscoring oversized halls.
   - Select 2 rooms → click **Compare Selected (2)** (`/allocations/compare`).
   - Search `240` attendees for `Lecture Hall` on `2026-12-16 09:00–10:00` → trigger **Near-Miss / Fallback** recommending `CENT-AUD`.
4. **Faculty Request → Alternative → Two-Step Admin Approval**:
   - As `neha.banahattimath@ciars.edu`, request `LHC301` on `2026-12-16 14:00–15:00` → redirected to **Ranked Alternatives** → select `CSE-LH1`.
   - As Admin, open **Review Queue** → **Step 1: Approve Proposal** → **Step 2: Confirm Booking** → inspect full `AllocationDecision` audit trail.
5. **Logout Session Kill**: Click **Log out** → press browser **Back** button → confirms redirect to `/login`.
6. **Engine 1 (DBMS Constraint) Live Proof**:
   ```powershell
   c:\MINI_project\.venv\Scripts\python.exe -c "from app import create_app; from app.extensions import db; from app.models import Facility; app=create_app(); app.app_context().push(); db.session.add(Facility(facility_code='BAD', facility_name='Bad', facility_type='Classroom', department_id=1, building_name='A', floor_number=0, capacity=-5)); db.session.commit()"
   ```
   Throws `IntegrityError: CHECK constraint failed: ck_facilities_capacity_positive`.
7. **Automated Test Suite**:
   ```powershell
   c:\MINI_project\.venv\Scripts\python.exe -m unittest discover -s c:\MINI_project\tests -v
   ```
   Runs all **79 tests** against SQLite `:memory:` (`79/79 OK`).

---

## 5. Important Questions & Answers (Viva / Review Prep)

### Q1. Did we use MongoDB or SQL for the backend, and why?
**Answer:** We used **SQL (Relational Database)** — **not MongoDB**. Specifically `SQLAlchemy 2.0` across **25 relational tables**, targeting **MySQL (InnoDB via PyMySQL)** in production and **SQLite** for local/in-memory testing.  
**Why SQL:**
1. Rooms, equipment, faculty, timetables, and bookings have strict many-to-one and many-to-many relationships enforced by foreign keys, unique constraints, and `CHECK` constraints.
2. Preventing double-booking requires ACID transactions (`READ COMMITTED`) and row-level `SELECT ... FOR UPDATE` locking.

### Q2. What technologies are used in the backend, and how is it structured?
**Answer:** Python 3.13 + Flask 3.1.1 using the **Application Factory pattern** (`create_app()`) with a 3-layer architecture:
- **Models (`app/models/`)**: 25 SQLAlchemy tables with database constraints.
- **Services (`app/services/`)**: Pure domain logic (ranking, clash detection, maintenance state machine, notifications).
- **Routes & Forms (`app/routes/`, `app/*_forms.py`)**: 10 Flask Blueprints + WTForms + global `CSRFProtect` + `@roles_required` RBAC.

### Q3. Why did you use a Two-Step Approval (`Approve` → `Confirm`) instead of single-click booking?
**Answer:** Between initial approval and final confirmation, a maintenance ticket could be opened or a new timetable class could be scheduled. Re-validating inside `confirm_allocation()` with row locking prevents double-booking and notifies faculty to pick a ranked alternative if blocked.

### Q4. How does the Capacity Fit score avoid wasting big auditoriums for small classes?
**Answer:** Rooms up to `1.25 × expected_attendees` receive full capacity marks (`30/30`). Larger rooms decay smoothly (`min(1.0, (expected_attendees * 1.25) / capacity) * 30`), so right-sized classrooms rank above oversized auditoriums.

### Q5. How do you measure if your Search & Ranking system works well?
**Answer:** Searches and user selections are logged in `SearchLog`, and `get_search_analytics()` computes **Mean Reciprocal Rank (MRR)**, **Top-1 Hit Rate**, **Average Selected Rank**, and **Zero-Result Rate** on the Administrator and Management Viewer dashboards.

### Q6. How are Timetable Exceptions handled without breaking the weekly schedule?
**Answer:** Recurring classes stay untouched in `timetable_entries`. Dated overrides (`Cancelled`, `Replacement`, `Additional`) are stored in `timetable_exceptions` and merged dynamically by `get_occurrences_for_date()`, which both the Timetable views and the Allocation clash detector call live.

### Q7. How did you secure authentication, authorization, and logout?
**Answer:**
- Passwords use `Werkzeug` salted hashes (`generate_password_hash`).
- Every POST form is protected by `Flask-WTF` `CSRFProtect`, and `/login?next=...` uses `safe_local_target()` against open redirects.
- Routes enforce `@roles_required(...)` (returning HTTP `403` when unauthorized).
- Logout increments `User.session_version` in the DB, clears `session`, deletes cookies, checks `enforce_session_version` per request, and sends `Cache-Control: no-store` headers so replayed cookies or browser Back navigation cannot access authenticated pages.

### Q8. How does each team member explain her Engine in 30 seconds?
- **Shalina (Engine 1 — Data & Integrity):** *"I designed 25 SQL tables with Primary/Foreign Keys, Unique constraints, `CHECK` constraints (`capacity > 0`, `end_time > start_time`), `READ COMMITTED` isolation, and `FOR UPDATE` locking so bad or conflicting data is blocked even if forms are bypassed."*
- **Niyati (Engine 2 — Logic & Rule):** *"I built the Eligibility Filter, `50/30/20` Weighted Ranking algorithm, Near-Miss Fallback, and 4-Way Timetable Clash Detector using Python `dict` hash maps and `set` intersections for $O(1)$ lookups and interval overlap checks."*
- **Misbah (Engine 3 — Interface & Access):** *"I built all 6 role dashboards, the Crimson Noir sidebar UI, WTForms, and server-side security checks (`@roles_required`, CSRF, `session_version` logout termination)."*
- **Vaibhavi (Engine 4 — Testing & Validation):** *"I built and ran 79 automated `unittest` cases across all modules using an isolated SQLite `:memory:` database, plus maintained the Test Table, Defect Log, and Root Cause Notes."*

---

## 6. Team GitHub Repositories & ZIP Sharing Checklist

### Individual Repositories (1 per Member)
- **Shalina:** `ciars-engine1-data-integrity` (see `docs/README_Engine1_Shalina.md`)
- **Niyati:** `ciars-engine2-logic-ranking` (see `docs/README_Engine2_Niyati.md`)
- **Misbah:** `ciars-engine3-interface-access` (see `docs/README_Engine3_Misbah.md`)
- **Vaibhavi:** `ciars-engine4-testing-validation` (see `docs/README_Engine4_Vaibhavi.md`)

### Push Rules
- **Push:** `.gitignore`, `.env.example`, `README.md` (member's Engine README), `requirements.txt`, `run.py`, `app/`, `tests/`, `docs/`.
- **Never Push (ignored by `.gitignore`):** `.venv/`, `.env`, `ciars_local.db`, `__pycache__/`, `*.pyc`.
- **When sharing by ZIP:** Extract directly to `C:\MINI_project\`, set each member's `git config --global user.name` & `user.email`, push incrementally by Gate (`Gate 0` → `Gate 4`), and if a teammate wants to run the app locally on her PC, recreate `.venv` with `python -m venv .venv` and `pip install -r requirements.txt`.
