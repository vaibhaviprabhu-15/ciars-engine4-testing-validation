# Engine 3 — Interface & Access (Web Technologies)

**Owner:** Misbah (Member 3)  
**Project:** CIARS (SCIRAS) — Smart College Infrastructure & Resource Allocation System  
**Course Evaluation:** KLE Technological University — Mini Project (Gates 0–4 / Reviews 01–05)  
**Engine Goal:** Build role-specific user interfaces, handle client-to-server HTTP requests, and re-verify all permissions and inputs on the server side.

---

## 1. Owned Files & Responsibilities

| Area | Files in Repository | Responsibility |
| :--- | :--- | :--- |
| **Security & RBAC** | `app/services/authorization.py`, `app/__init__.py` | `roles_required(*role_names)` decorator, `403`/`404` handlers, session-version check, `no-store` cache headers |
| **Blueprints / Routes** | `app/routes/auth.py`, `dashboard.py`, `allocations.py`, `faculty.py`, `student.py`, `timetable.py`, `academic.py`, `infrastructure.py`, `notifications.py`, `users.py` | Request handling, role routing, JSON APIs for dependent dropdowns, CSV export |
| **Server-Side Forms** | `app/forms.py`, `allocation_forms.py`, `faculty_forms.py`, `academic_forms.py`, `infrastructure_forms.py`, `timetable_forms.py` | WTForms validation + global Flask-WTF CSRF protection |
| **Templates & Assets** | `app/templates/**/*.html`, `app/static/css/ciars.css`, `app/static/js/ciars.js` | Crimson Noir glassmorphic sidebar UI, 6 role dashboards, score bars, comparison page, weekly timetable grid |

---

## 2. Role-Based Screens & Server-Side Access Controls

| Role | Home Dashboard | Allowed Actions | Blocked on Server (`403`) |
| :--- | :--- | :--- | :--- |
| **Administrator** | `/dashboard/administrator` | Full approvals, infrastructure, academic setup, faculty/staff/student management, search analytics | — |
| **Coordinator** | `/dashboard/coordinator` | Academic setup, timetable entries & exceptions, availability search, student preview | Admin approval queue, user creation |
| **Faculty** | `/faculty/` | Space & equipment requests, alternative selection, personal bookings & timetable | Other users' requests, admin review, user management |
| **Maintenance / Finance** | `/dashboard/maintenance` | Prioritized open tickets, update status/cost/vendor, facility directory | Timetable editing, allocation approvals |
| **Management Viewer** | `/dashboard/management` | Read-only KPIs, top booked rooms, search quality metrics (MRR) | All write/edit/approval routes |
| **Student** | `/student/` | View division timetable, today's classes, cancelled/replacement/additional changes, subject–lecturer list | Request submission (`/allocations/requests/new`), admin/user routes |

---

## 3. Server-Side Re-Validation & Security Mechanisms

Client-side HTML/JS controls (`min`, `required`, hidden panels) are treated as UX helpers only—every request is re-validated on the server:
1. **`@roles_required(...)` Enforcement**: Every protected route verifies `current_user.is_active` and `current_user.role.name` before executing business logic.
2. **Global `CSRFProtect`**: Every `POST` form (`login`, `logout`, approvals, timetable edits, user creation) requires a valid CSRF token.
3. **Strict Logout Session Termination**: `POST /logout` increments `User.session_version` in the database, calls `logout_user()`, clears `session`, deletes session/remember cookies, and sends `Cache-Control: no-store, no-cache, must-revalidate, max-age=0` so pressing the browser Back button cannot reopen authenticated pages.
4. **Open-Redirect Protection**: `safe_local_target()` in `app/routes/auth.py` rejects external URLs on `/login?next=...`.
5. **Role-Scoped Queries**: `global_search()` hides private `AllocationRequest`s from Students and shows Faculty only their own requests.

---

## 4. Gate-by-Gate Commit Plan (Individual Git Repository)

1. **Gate 0 / Review 01**: UI wireframes, role-permission matrix, and `base.html` + `auth.py` login/logout skeleton.
2. **Gate 1 / Review 02**: Infrastructure routes/templates (`departments`, `facilities`, `equipment`, `maintenance`) + `roles_required` decorator.
3. **Gate 2 / Review 03**: Availability Search UI (custom weights, score progress bars, comparison page), Faculty Portal, and Notifications Inbox.
4. **Gate 3 / Review 04**: Academic Setup UI, Weekly Timetable Grid + CSV export + JSON APIs, Student Dashboard, Crimson Noir sidebar UI, and session-version logout fix.
5. **Gate 4 / Review 05**: Responsive mobile sidebar check, accessibility & error pages (`403`/`404`), final UI polish.

---

## 5. How to Explain & Demo in Viva

- **Key Message**: *"Every role has a dedicated workspace and sidebar, and even if a user edits URLs or bypasses client-side JavaScript, Flask re-checks role authorization, CSRF tokens, ownership, and session validity on the server."*
- **Live Demo Proof**:
  1. Log in as **Student** (`student@ciars.edu`) → show the Student Dashboard (`/student/`), then manually type `/users/` or `/allocations/review` in the URL bar to show the **`403 — Access Denied`** screen.
  2. Click **Log out**, press the browser **Back** button, and show it immediately redirects to `/login`.
