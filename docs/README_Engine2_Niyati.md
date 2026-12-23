# Engine 2 — Logic & Rule (Data Structures & Programming)

**Owner:** Niyati (Member 2)  
**Project:** CIARS (SCIRAS) — Smart College Infrastructure & Resource Allocation System  
**Course Evaluation:** KLE Technological University — Mini Project (Gates 0–4 / Reviews 01–05)  
**Engine Goal:** Implement the core business algorithms and hand-built rule structures—and justify why each algorithm and data structure was chosen.

---

## 1. Owned Files & Responsibilities

| Module | File | Core Logic & Rules |
| :--- | :--- | :--- |
| **Search, Ranking & Allocations** | `app/services/allocation.py` | Hard-constraint eligibility filter, weighted 0–100 scoring, custom normalized weights, multi-factor signals, near-miss fallback, global search, MRR analytics, two-step approval workflow |
| **Timetable & Clash Detection** | `app/services/timetable.py` | Live date occurrence resolution, 4-way clash detector (facility, faculty, student group, confirmed bookings), weekly grid coordinate calculation |
| **Infrastructure & Maintenance** | `app/services/infrastructure.py` | Live `facility_availability()`, equipment stock assignment guard, maintenance transition state machine (`ALLOWED_TRANSITIONS`) |
| **Academic Rules** | `app/services/academic_foundation.py` | Date containment (term within year), semester bounds within program duration |
| **Notifications** | `app/services/notifications.py` | Automated event-driven inbox notifications |

---

## 2. Algorithms & Data Structures (With Design Justification)

### A. Two-Stage Search & Ranking Pipeline (`facility_eligibility` + `score_facility`)
1. **Stage 1 — Hard-Constraint Filtering (`facility_eligibility`)**:
   - Rejects rooms violating operational status, open maintenance, type, capacity, accessibility, equipment stock/health, confirmed booking overlaps, or live timetable occurrences—accumulating human-readable `reasons` per rejected facility.
2. **Stage 2 — Weighted Relevance Scoring (`score_facility`)**:
   - Default weights: `RANKING_WEIGHTS = {"equipment": 50, "capacity": 30, "building": 20}` (plus selectable presets & custom normalized weights summing to `100%`).
   - **Capacity-Fit Decay Curve**: Rooms within `1.25 × expected_attendees` receive full capacity marks; oversized rooms decay via $\min\left(1.0, \frac{1.25 \times \text{attendees}}{\text{capacity}}\right) \times w_{\text{cap}}$ so right-sized classrooms rank above auditoriums.
   - **Deterministic Tie-Breaker**: Sorted by `(-score, facility_name.lower())`.
   - **Data Structure Choice**: Uses Python `dict` hash maps (`equipment_id -> FacilityEquipment`, `facility_id -> pending_request_count`) for $O(1)$ lookups instead of nested $O(N \times M)$ scans.

### B. Near-Miss Time-Shift & Relaxed-Constraint Fallback (`_find_near_miss_suggestions`)
- When 0 exact matches exist, explores `±30, ±60, ±90, ±120` min shifts and relaxed type/department/accessibility filters.
- **Data Structure Choice**: Uses a `set` of `(kind, facility_id, start_time, end_time)` tuples (`seen_keys`) for $O(1)$ deduplication before sorting top 8 alternatives.

### C. Timetable Occurrence Merge & 4-Way Clash Detection (`get_occurrences_for_date`)
- Keeps recurring weekly schedules separate from dated `TimetableException` overrides (`Cancelled`, `Replacement`, `Additional`).
- **Data Structure Choice**: Uses `set` (`suppressed_entry_ids`, `faculty_ids`) for $O(1)$ suppression lookup and set intersection (`faculty_ids & other_fac`) to catch faculty double-booking, paired with interval intersection `s1 < e2 and e1 > s2`.

### D. Maintenance State Machine & Search Analytics
- `ALLOWED_TRANSITIONS` dictionary enforces `Reported → In Progress → Resolved → Closed` (blocking invalid transitions or resolving without `resolution_details`).
- `get_search_analytics()` computes **Mean Reciprocal Rank (MRR)** $= \frac{1}{|Q|} \sum \frac{1}{\text{selected\_rank}}$, **Top-1 Hit Rate**, and **Zero-Result Rate**.

---

## 3. Gate-by-Gate Commit Plan (Individual Git Repository)

1. **Gate 0 / Review 01**: Document ranking formula, capacity-fit curve, and interval-overlap pseudocode in `README.md`.
2. **Gate 1 / Review 02**: Commit `infrastructure.py` (`facility_availability`, equipment stock checks, `ALLOWED_TRANSITIONS` state machine).
3. **Gate 2 / Review 03**: Commit `allocation.py` (`facility_eligibility`, `score_facility`, `recommend_alternatives`, near-miss fallback, `SearchLog` MRR).
4. **Gate 3 / Review 04**: Commit `academic_foundation.py` and `timetable.py` (4-way clash detection, exception merge, weekly grid percentages).
5. **Gate 4 / Review 05**: Refactor edge cases, verify time complexities, and document algorithm benchmarks.

---

## 4. How to Explain & Demo in Viva

- **Key Message**: *"I built the Search & Ranking engine and Timetable Clash Detector by hand using hash maps (`dict`) and `set` intersections for $O(1)$ lookups, plus an interval-overlap algorithm that merges recurring schedules with dated exceptions."*
- **Live Demo Proof**: Run an Availability Search for `60` attendees on `/allocations/availability` and show how a 70-seat room outscores a 250-seat auditorium via the `1.25×` capacity-fit curve, then trigger a `0`-match search to show the near-miss fallback.
