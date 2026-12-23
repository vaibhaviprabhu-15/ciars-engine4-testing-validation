# Engine 1 — Data & Integrity (Database Management Systems)

**Owner:** Shalina (Member 1)  
**Project:** CIARS (SCIRAS) — Smart College Infrastructure & Resource Allocation System  
**Course Evaluation:** KLE Technological University — Mini Project (Gates 0–4 / Reviews 01–05)  
**Engine Goal:** Design tables, primary/foreign keys, unique constraints, and `CHECK` constraints so bad data cannot enter the database—even if web forms are bypassed.

---

## 1. Owned Files & Responsibilities

| Area | Files in Repository | Responsibility |
| :--- | :--- | :--- |
| **Core Auth & Profiles** | `app/models/user.py`, `app/models/faculty_profile.py`, `app/models/student_profile.py` | `Role`, `User` (`session_version` for logout invalidation), `FacultyProfile`, `StudentProfile` |
| **Infrastructure & Maintenance** | `app/models/department.py`, `app/models/facility.py`, `app/models/equipment.py`, `app/models/facility_equipment.py`, `app/models/maintenance.py` | Rooms, equipment stock, facility-equipment mapping, maintenance records & costs |
| **Allocations & Analytics** | `app/models/allocation_request.py`, `app/models/request_equipment.py`, `app/models/allocation.py`, `app/models/allocation_decision.py`, `app/models/search_log.py`, `app/models/notification.py` | Request lifecycle, confirmed bookings, immutable decision audit log, `SearchLog` |
| **Academic & Timetable** | `app/models/academic_year.py`, `app/models/academic_term.py`, `app/models/program.py`, `app/models/student_group.py`, `app/models/subject.py`, `app/models/timetable.py` | Academic hierarchy, recurring entries, faculty/equipment links, exceptions, change history |
| **Config, Migrations & Seeding** | `app/config.py`, `app/migrations/__init__.py`, `app/services/setup.py`, `app/services/seed.py` | `READ COMMITTED` MySQL isolation, additive `upgrade-*` migrations, idempotent seed data |

---

## 2. Database Schema & Integrity Guarantees (25 Tables)

### Key Constraints That Reject Bad Data at the Database Level
Even if someone skips Flask/WTForms and inserts directly via SQL or ORM:

1. **Foreign Key Integrity**:
   - `facilities.department_id → departments.id`
   - `facility_equipment.(facility_id, equipment_id) → (facilities.id, equipment.id)`
   - `allocation_requests.(requester_id, department_id) → (users.id, departments.id)`
   - `timetable_entries.(academic_term_id, program_id, student_group_id, subject_id, facility_id)`
   - `student_profiles.(user_id, program_id, student_group_id)`
2. **Unique Constraints (`uq_*`)**:
   - `departments.code`, `departments.name`
   - `facilities.facility_code`, `equipment.equipment_code`
   - `uq_facility_equipment (facility_id, equipment_id)` — prevents duplicate equipment rows per room
   - `uq_request_equipment (request_id, equipment_id)`
   - `uq_term_year_code (academic_year_id, term_code)`
   - `uq_student_group_cohort (program_id, academic_year_id, semester_number, division)` — prevents duplicate division cohorts
   - `uq_tt_entry_faculty (timetable_entry_id, faculty_user_id)` & `uq_tt_entry_equip (timetable_entry_id, equipment_id)`
3. **Database `CHECK` Constraints (`ck_*`)**:
   - `ck_facilities_capacity_positive`: `capacity > 0`
   - `ck_equipment_qty_nonneg`: `total_quantity >= 0`
   - `ck_facility_equipment_qty_positive`: `quantity > 0`
   - `ck_alloc_req_attendees_pos`: `expected_attendees > 0` & `ck_alloc_req_time_order`: `end_time > start_time`
   - `ck_acad_year_dates` & `ck_acad_term_dates`: `end_date > start_date`
   - `ck_program_semesters_pos`, `ck_group_semester_pos`, `ck_group_strength_pos`, `ck_subject_sem_pos`, `ck_subject_credits_pos`
   - `ck_tt_entry_time_order`: `end_time > start_time`, `ck_tt_entry_dates`: `effective_end_date >= effective_start_date`, `ck_tt_entry_dow`: `day_of_week >= 0 AND day_of_week <= 6`
4. **Concurrency & Transaction Safety**:
   - MySQL engine configured with `isolation_level="READ COMMITTED"` in `app/config.py`.
   - Row-level `SELECT ... FOR UPDATE` locking (`_apply_row_lock`) during booking approvals, confirmations, and timetable updates.
   - Optimistic concurrency `version` column on `timetable_entries`.

---

## 3. Gate-by-Gate Commit Plan (Individual Git Repository)

1. **Gate 0 / Review 01**: Initialize repo with `.gitignore`, ER diagram notes, and table design for `roles`, `departments`, `users`, `facilities`.
2. **Gate 1 / Review 02**: Commit core infrastructure models + `CHECK` / `UNIQUE` constraints + `init-ciars` and `upgrade-infrastructure` migrations.
3. **Gate 2 / Review 03**: Commit allocation, audit trail (`AllocationDecision`), `SearchLog`, `FacultyProfile`, and `Notification` models + `upgrade-allocation-*` migrations.
4. **Gate 3 / Review 04**: Commit Academic Foundation, Timetable (`v1`/`v2`), `StudentProfile` models, and 5th Sem BCA Div A `seed.py` dataset.
5. **Gate 4 / Review 05**: Final schema verification, MySQL + SQLite migration test, and final documentation.

---

## 4. How to Explain & Demo in Viva

- **Key Message**: *"Even if someone bypasses the HTML form or WTForms, the database itself rejects invalid capacities, reversed dates/times, duplicate cohorts, and orphaned records via `CHECK`, `UNIQUE`, and `FOREIGN KEY` constraints."*
- **Live Demo Proof**: Show `app/models/facility.py` and `app/models/timetable.py`, then run a quick Python snippet inserting `capacity=0` or `end_time < start_time` directly into SQLAlchemy to show the `IntegrityError` raised by the DB engine.
