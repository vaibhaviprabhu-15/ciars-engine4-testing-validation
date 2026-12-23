from datetime import date, time

from app.services.academic_foundation import (
    create_academic_term,
    create_academic_year,
    create_program,
    create_student_group,
    create_subject,
    update_working_day,
)
from app.services.allocation import (
    ConfirmationBlockedError,
    approve_request,
    confirm_allocation,
    create_allocation_request,
    facility_eligibility,
)
from app.services.faculty import create_faculty_account
from app.services.infrastructure import (
    assign_equipment_to_facility,
    create_equipment,
    create_facility,
    report_maintenance,
)
from app.services.timetable import (
    TimetableError,
    build_weekly_grid,
    create_timetable_entry,
    create_timetable_exception,
    deactivate_timetable_entry,
    get_facility_timetable_occurrences,
    get_occurrences_for_date,
    update_timetable_entry,
)
from tests.helpers import CiarsTestCase


class TimetableTests(CiarsTestCase):
    def setUp(self):
        super().setUp()
        self.fac1 = create_faculty_account(
            email="f1@test.edu",
            full_name="Prof. One",
            password="Password123!",
            employee_code="F01",
            department_id=self.dept_cse.id,
        ).user
        self.fac2 = create_faculty_account(
            email="f2@test.edu",
            full_name="Prof. Two",
            password="Password123!",
            employee_code="F02",
            department_id=self.dept_cse.id,
        ).user
        self.room1 = create_facility(
            facility_code="TT-R1",
            facility_name="Room 1",
            facility_type="Lecture Hall",
            department_id=self.dept_cse.id,
            building_name="Block A",
            floor_number=0,
            capacity=70,
        )
        self.room2 = create_facility(
            facility_code="TT-R2",
            facility_name="Room 2",
            facility_type="Lecture Hall",
            department_id=self.dept_cse.id,
            building_name="Block A",
            floor_number=1,
            capacity=70,
        )
        self.small_room = create_facility(
            facility_code="TT-SM",
            facility_name="Small Room",
            facility_type="Lecture Hall",
            department_id=self.dept_cse.id,
            building_name="Block A",
            floor_number=0,
            capacity=20,
        )
        self.eq = create_equipment(
            equipment_code="TT-EQ",
            equipment_name="Smart Board",
            category="Audio/Visual",
            total_quantity=2,
        )
        assign_equipment_to_facility(facility_id=self.room1.id, equipment_id=self.eq.id, quantity=1)

        self.year = create_academic_year(
            year_label="2026-27",
            start_date=date(2026, 7, 1),
            end_date=date(2027, 6, 30),
            is_current=True,
        )
        self.term = create_academic_term(
            academic_year_id=self.year.id,
            term_code="ODD-26",
            term_name="Odd 2026",
            start_date=date(2026, 8, 1),
            end_date=date(2026, 12, 31),
            is_current=True,
        )
        self.prog = create_program(
            department_id=self.dept_cse.id,
            program_code="BTECH-CSE",
            program_name="B.Tech CSE",
            duration_semesters=8,
        )
        self.grp_a = create_student_group(
            program_id=self.prog.id,
            academic_year_id=self.year.id,
            group_code="CSE-5A",
            semester_number=5,
            division="A",
            expected_strength=60,
        )
        self.grp_b = create_student_group(
            program_id=self.prog.id,
            academic_year_id=self.year.id,
            group_code="CSE-5B",
            semester_number=5,
            division="B",
            expected_strength=60,
        )
        self.subj1 = create_subject(
            department_id=self.dept_cse.id,
            program_id=self.prog.id,
            subject_code="CS501",
            subject_name="Systems",
            semester_number=5,
        )
        self.subj2 = create_subject(
            department_id=self.dept_cse.id,
            program_id=self.prog.id,
            subject_code="CS502",
            subject_name="Networks",
            semester_number=5,
        )

    def _make_entry(self, **overrides):
        params = dict(
            academic_term_id=self.term.id,
            program_id=self.prog.id,
            student_group_id=self.grp_a.id,
            subject_id=self.subj1.id,
            facility_id=self.room1.id,
            day_of_week=0,
            start_time=time(9, 0),
            end_time=time(10, 0),
            effective_start_date=date(2026, 8, 1),
            effective_end_date=date(2026, 12, 31),
            faculty_user_ids=[self.fac1.id],
            actor_id=self.admin.id,
        )
        params.update(overrides)
        return create_timetable_entry(**params)

    def test_01_create_recurring_entry_succeeds(self):
        entry = self._make_entry()
        self.assertEqual(entry.version, 1)
        self.assertEqual(len(entry.history), 1)

    def test_02_rejects_end_before_start(self):
        with self.assertRaises(TimetableError):
            self._make_entry(start_time=time(11, 0), end_time=time(10, 0))

    def test_03_rejects_dates_outside_term(self):
        with self.assertRaises(TimetableError):
            self._make_entry(effective_start_date=date(2026, 7, 15))

    def test_04_rejects_non_working_day(self):
        with self.assertRaises(TimetableError):
            self._make_entry(day_of_week=6)

    def test_05_rejects_outside_working_hours(self):
        with self.assertRaises(TimetableError):
            self._make_entry(start_time=time(7, 0), end_time=time(8, 0))

    def test_06_rejects_undersized_facility(self):
        with self.assertRaises(TimetableError):
            self._make_entry(facility_id=self.small_room.id)

    def test_07_rejects_missing_required_equipment(self):
        with self.assertRaises(TimetableError):
            self._make_entry(facility_id=self.room2.id, equipment_reqs=[(self.eq.id, 1)])

    def test_08_rejects_facility_under_maintenance(self):
        report_maintenance(
            reported_by_id=self.admin.id,
            facility_id=self.room1.id,
            title="Roof Leak",
            description="Closed",
        )
        with self.assertRaises(TimetableError):
            self._make_entry()

    def test_09_blocks_facility_clash(self):
        self._make_entry()
        with self.assertRaises(TimetableError):
            self._make_entry(student_group_id=self.grp_b.id, subject_id=self.subj2.id, faculty_user_ids=[self.fac2.id])

    def test_10_blocks_student_group_clash(self):
        self._make_entry()
        with self.assertRaises(TimetableError):
            self._make_entry(facility_id=self.room2.id, subject_id=self.subj2.id, faculty_user_ids=[self.fac2.id])

    def test_11_blocks_faculty_clash(self):
        self._make_entry()
        with self.assertRaises(TimetableError):
            self._make_entry(facility_id=self.room2.id, student_group_id=self.grp_b.id, subject_id=self.subj2.id)

    def test_12_blocks_confirmed_allocation_clash(self):
        # Monday 2026-12-14
        req = create_allocation_request(
            requester=self.fac1,
            department_id=self.dept_cse.id,
            facility_type="Lecture Hall",
            purpose="Workshop",
            event_date=date(2026, 12, 14),
            start_time=time(9, 0),
            end_time=time(10, 0),
            expected_attendees=50,
            requested_facility_id=self.room1.id,
        )
        alloc = approve_request(req, actor=self.admin)
        confirm_allocation(alloc, actor=self.admin)
        with self.assertRaises(TimetableError):
            self._make_entry()

    def test_13_optimistic_concurrency_version_check(self):
        entry = self._make_entry()
        update_timetable_entry(
            entry,
            expected_version=1,
            facility_id=self.room1.id,
            day_of_week=0,
            start_time=time(9, 0),
            end_time=time(10, 0),
            effective_start_date=date(2026, 8, 1),
            effective_end_date=date(2026, 12, 31),
            faculty_user_ids=[self.fac1.id],
            actor_id=self.admin.id,
        )
        self.assertEqual(entry.version, 2)
        with self.assertRaises(TimetableError):
            update_timetable_entry(
                entry,
                expected_version=1,
                facility_id=self.room2.id,
                day_of_week=0,
                start_time=time(9, 0),
                end_time=time(10, 0),
                effective_start_date=date(2026, 8, 1),
                effective_end_date=date(2026, 12, 31),
                faculty_user_ids=[self.fac1.id],
            )

    def test_14_deactivate_removes_future_occurrences(self):
        entry = self._make_entry()
        self.assertEqual(len(get_occurrences_for_date(date(2026, 12, 14))), 1)
        deactivate_timetable_entry(entry, actor_id=self.admin.id)
        self.assertEqual(len(get_occurrences_for_date(date(2026, 12, 14))), 0)

    def test_15_cancelled_exception_frees_room_only_on_exception_date(self):
        entry = self._make_entry()
        create_timetable_exception(
            exception_type="Cancelled",
            academic_term_id=self.term.id,
            student_group_id=self.grp_a.id,
            subject_id=self.subj1.id,
            exception_date=date(2026, 12, 14),
            reason="Holiday",
            timetable_entry_id=entry.id,
            actor_id=self.admin.id,
        )
        self.assertEqual(len(get_facility_timetable_occurrences(self.room1.id, date(2026, 12, 14))), 0)
        self.assertEqual(len(get_facility_timetable_occurrences(self.room1.id, date(2026, 12, 21))), 1)

    def test_16_replacement_exception_same_date_room_swap(self):
        entry = self._make_entry()
        create_timetable_exception(
            exception_type="Replacement",
            academic_term_id=self.term.id,
            student_group_id=self.grp_a.id,
            subject_id=self.subj1.id,
            exception_date=date(2026, 12, 14),
            facility_id=self.room2.id,
            start_time=time(9, 0),
            end_time=time(10, 0),
            reason="Audio upgrade in Room 1",
            timetable_entry_id=entry.id,
            actor_id=self.admin.id,
        )
        self.assertEqual(len(get_facility_timetable_occurrences(self.room1.id, date(2026, 12, 14))), 0)
        self.assertEqual(len(get_facility_timetable_occurrences(self.room2.id, date(2026, 12, 14))), 1)

    def test_17_replacement_exception_moved_date(self):
        entry = self._make_entry()
        create_timetable_exception(
            exception_type="Replacement",
            academic_term_id=self.term.id,
            student_group_id=self.grp_a.id,
            subject_id=self.subj1.id,
            exception_date=date(2026, 12, 14),
            replacement_date=date(2026, 12, 15),
            facility_id=self.room2.id,
            start_time=time(11, 0),
            end_time=time(12, 0),
            reason="Moved to Tuesday",
            timetable_entry_id=entry.id,
        )
        self.assertEqual(len(get_facility_timetable_occurrences(self.room1.id, date(2026, 12, 14))), 0)
        self.assertEqual(len(get_facility_timetable_occurrences(self.room2.id, date(2026, 12, 15))), 1)

    def test_18_additional_one_off_session_and_clash_detection(self):
        create_timetable_exception(
            exception_type="Additional",
            academic_term_id=self.term.id,
            student_group_id=self.grp_a.id,
            subject_id=self.subj2.id,
            exception_date=date(2026, 12, 16),
            facility_id=self.room1.id,
            start_time=time(13, 0),
            end_time=time(14, 0),
            faculty_user_id=self.fac1.id,
            reason="Extra tutorial",
        )
        self.assertEqual(len(get_facility_timetable_occurrences(self.room1.id, date(2026, 12, 16))), 1)
        with self.assertRaises(TimetableError):
            create_timetable_exception(
                exception_type="Additional",
                academic_term_id=self.term.id,
                student_group_id=self.grp_b.id,
                subject_id=self.subj2.id,
                exception_date=date(2026, 12, 16),
                facility_id=self.room1.id,
                start_time=time(13, 30),
                end_time=time(14, 30),
                faculty_user_id=self.fac2.id,
                reason="Clashing extra",
            )

    def test_19_exception_validates_parent_weekday(self):
        entry = self._make_entry(day_of_week=0)
        with self.assertRaises(TimetableError):
            create_timetable_exception(
                exception_type="Cancelled",
                academic_term_id=self.term.id,
                student_group_id=self.grp_a.id,
                subject_id=self.subj1.id,
                exception_date=date(2026, 12, 15),  # Tuesday, not Monday
                reason="Wrong day",
                timetable_entry_id=entry.id,
            )

    def test_20_allocation_eligibility_blocks_timetable_overlap(self):
        self._make_entry(day_of_week=0, start_time=time(9, 0), end_time=time(10, 0))
        elig, excl = facility_eligibility(
            event_date=date(2026, 12, 14),
            start_time=time(9, 30),
            end_time=time(10, 30),
            expected_attendees=40,
            facility_type="Lecture Hall",
        )
        self.assertEqual([f.facility_code for f in elig], ["TT-R2"])
        self.assertTrue(any("Timetable clash" in r for r in excl[0]["reasons"]))

    def test_21_allocation_confirm_blocked_if_timetable_entry_added_after_approval(self):
        req = create_allocation_request(
            requester=self.fac1,
            department_id=self.dept_cse.id,
            facility_type="Lecture Hall",
            purpose="Club Meet",
            event_date=date(2026, 12, 14),
            start_time=time(14, 0),
            end_time=time(15, 0),
            expected_attendees=40,
            requested_facility_id=self.room1.id,
        )
        alloc = approve_request(req, actor=self.admin)
        self._make_entry(day_of_week=0, start_time=time(14, 0), end_time=time(15, 0))
        with self.assertRaises(ConfirmationBlockedError):
            confirm_allocation(alloc, actor=self.admin)

    def test_22_weekly_grid_contains_break_strip_and_six_days(self):
        self._make_entry()
        grid = build_weekly_grid(date(2026, 12, 14))
        self.assertEqual(len(grid["days"]), 6)
        self.assertGreater(grid["break_top_pct"], 0)
        self.assertEqual(len(grid["days"][0]["occurrences"]), 1)

    def test_23_faculty_timetable_route_scopes_to_faculty(self):
        self._make_entry(faculty_user_ids=[self.fac1.id])
        self._make_entry(
            facility_id=self.room2.id,
            student_group_id=self.grp_b.id,
            subject_id=self.subj2.id,
            day_of_week=1,
            faculty_user_ids=[self.fac2.id],
        )
        self.login_as("f1@test.edu", "Password123!")
        resp = self.client.get("/timetable/?date=2026-12-14")
        self.assertIn(b"CS501", resp.data)
        self.assertNotIn(b"CS502", resp.data)

    def test_24_timetable_csv_export_route(self):
        self._make_entry()
        self.login_as("coord@test.edu", "CoordPassword123!")
        resp = self.client.get("/timetable/export.csv?date=2026-12-14")
        self.assertEqual(resp.status_code, 200)
        self.assertIn(b"CS501", resp.data)

    def test_25_dependent_dropdown_json_endpoints(self):
        self.login_as("coord@test.edu", "CoordPassword123!")
        r1 = self.client.get(f"/timetable/api/program-data/{self.prog.id}")
        self.assertEqual(r1.status_code, 200)
        data = r1.get_json()
        self.assertEqual(len(data["groups"]), 2)
        self.assertEqual(len(data["subjects"]), 2)
        r2 = self.client.get(f"/timetable/api/year-terms/{self.year.id}")
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(len(r2.get_json()["terms"]), 1)

    def test_26_working_day_hours_block_late_evening_entry(self):
        update_working_day(0, is_working_day=True, day_start_time=time(8, 0), day_end_time=time(16, 0))
        with self.assertRaises(TimetableError):
            self._make_entry(start_time=time(15, 30), end_time=time(16, 30))

    def test_27_replacement_checks_clash_with_confirmed_allocation(self):
        entry = self._make_entry()
        req = create_allocation_request(
            requester=self.fac2,
            department_id=self.dept_cse.id,
            facility_type="Lecture Hall",
            purpose="Confirmed Slot",
            event_date=date(2026, 12, 15),
            start_time=time(11, 0),
            end_time=time(12, 0),
            expected_attendees=40,
            requested_facility_id=self.room2.id,
        )
        alloc = approve_request(req, actor=self.admin)
        confirm_allocation(alloc, actor=self.admin)
        with self.assertRaises(TimetableError):
            create_timetable_exception(
                exception_type="Replacement",
                academic_term_id=self.term.id,
                student_group_id=self.grp_a.id,
                subject_id=self.subj1.id,
                exception_date=date(2026, 12, 14),
                replacement_date=date(2026, 12, 15),
                facility_id=self.room2.id,
                start_time=time(11, 0),
                end_time=time(12, 0),
                reason="Clashes with confirmed booking",
                timetable_entry_id=entry.id,
            )

    def test_28_timetable_ui_create_entry_post(self):
        self.login_as("coord@test.edu", "CoordPassword123!")
        resp = self.client.post(
            "/timetable/entries/new",
            data={
                "academic_term_id": self.term.id,
                "program_id": self.prog.id,
                "student_group_id": self.grp_a.id,
                "subject_id": self.subj1.id,
                "facility_id": self.room1.id,
                "day_of_week": 2,
                "start_time": "10:15",
                "end_time": "11:15",
                "effective_start_date": "2026-08-01",
                "effective_end_date": "2026-12-31",
                "faculty_user_ids": [self.fac1.id],
                "session_kind": "Lecture",
            },
            follow_redirects=True,
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(len(get_occurrences_for_date(date(2026, 12, 16))), 1)
