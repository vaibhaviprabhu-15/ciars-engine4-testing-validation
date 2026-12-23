from datetime import date, time

from app.services.academic_foundation import (
    AcademicFoundationError,
    create_academic_term,
    create_academic_year,
    create_program,
    create_student_group,
    create_subject,
    delete_academic_year,
    update_academic_year,
    update_working_day,
)
from tests.helpers import CiarsTestCase


class AcademicFoundationTests(CiarsTestCase):
    def test_01_academic_year_date_validation(self):
        with self.assertRaises(AcademicFoundationError):
            create_academic_year(
                year_label="BAD",
                start_date=date(2026, 6, 1),
                end_date=date(2026, 5, 1),
            )
        yr = create_academic_year(
            year_label="2026-27",
            start_date=date(2026, 7, 1),
            end_date=date(2027, 6, 30),
            is_current=True,
        )
        self.assertTrue(yr.is_current)

    def test_02_term_must_stay_within_academic_year(self):
        yr = create_academic_year(
            year_label="2026-27",
            start_date=date(2026, 7, 1),
            end_date=date(2027, 6, 30),
        )
        with self.assertRaises(AcademicFoundationError):
            create_academic_term(
                academic_year_id=yr.id,
                term_code="OUT",
                term_name="Out of Bounds",
                start_date=date(2026, 5, 1),
                end_date=date(2026, 12, 1),
            )
        term = create_academic_term(
            academic_year_id=yr.id,
            term_code="ODD-26",
            term_name="Odd 2026",
            start_date=date(2026, 8, 1),
            end_date=date(2026, 12, 31),
        )
        self.assertEqual(term.term_code, "ODD-26")

    def test_03_program_and_student_group_constraints(self):
        yr = create_academic_year(
            year_label="2026-27",
            start_date=date(2026, 7, 1),
            end_date=date(2027, 6, 30),
        )
        prog = create_program(
            department_id=self.dept_cse.id,
            program_code="BTECH-CSE",
            program_name="B.Tech CSE",
            duration_semesters=8,
        )
        with self.assertRaises(AcademicFoundationError):
            create_student_group(
                program_id=prog.id,
                academic_year_id=yr.id,
                group_code="BAD-SEM",
                semester_number=10,
                division="A",
                expected_strength=60,
            )
        grp = create_student_group(
            program_id=prog.id,
            academic_year_id=yr.id,
            group_code="CSE-5A",
            semester_number=5,
            division="A",
            expected_strength=60,
        )
        self.assertEqual(grp.group_code, "CSE-5A")
        with self.assertRaises(AcademicFoundationError):
            create_student_group(
                program_id=prog.id,
                academic_year_id=yr.id,
                group_code="CSE-5A-DUP",
                semester_number=5,
                division="A",
                expected_strength=60,
            )

    def test_04_subject_validation(self):
        prog = create_program(
            department_id=self.dept_cse.id,
            program_code="BTECH-CSE",
            program_name="B.Tech CSE",
            duration_semesters=8,
        )
        with self.assertRaises(AcademicFoundationError):
            create_subject(
                department_id=self.dept_cse.id,
                program_id=prog.id,
                subject_code="CS999",
                subject_name="Invalid Sem",
                semester_number=9,
            )
        subj = create_subject(
            department_id=self.dept_cse.id,
            program_id=prog.id,
            subject_code="CS501",
            subject_name="Algorithms",
            semester_number=5,
            credits=4,
            session_type="Lecture",
        )
        self.assertEqual(subj.subject_code, "CS501")

    def test_05_delete_year_blocked_when_referenced(self):
        yr = create_academic_year(
            year_label="2026-27",
            start_date=date(2026, 7, 1),
            end_date=date(2027, 6, 30),
        )
        create_academic_term(
            academic_year_id=yr.id,
            term_code="ODD",
            term_name="Odd",
            start_date=date(2026, 8, 1),
            end_date=date(2026, 12, 31),
        )
        with self.assertRaises(AcademicFoundationError):
            delete_academic_year(yr)

    def test_06_update_year_blocks_shrinking_past_term(self):
        yr = create_academic_year(
            year_label="2026-27",
            start_date=date(2026, 7, 1),
            end_date=date(2027, 6, 30),
        )
        create_academic_term(
            academic_year_id=yr.id,
            term_code="ODD",
            term_name="Odd",
            start_date=date(2026, 8, 1),
            end_date=date(2026, 12, 31),
        )
        with self.assertRaises(AcademicFoundationError):
            update_academic_year(
                yr,
                year_label="2026-27",
                start_date=date(2026, 9, 1),
                end_date=date(2027, 6, 30),
            )

    def test_07_working_day_update_validation(self):
        with self.assertRaises(AcademicFoundationError):
            update_working_day(0, is_working_day=True, day_start_time=time(17, 0), day_end_time=time(8, 0))
        row = update_working_day(6, is_working_day=False, day_start_time=time(8, 0), day_end_time=time(17, 45))
        self.assertFalse(row.is_working_day)

    def test_08_academic_web_ui_crud_routes(self):
        self.login_as("coord@test.edu", "CoordPassword123!")
        r1 = self.client.post(
            "/academic/years",
            data={
                "year_label": "2026-27",
                "start_date": "2026-07-01",
                "end_date": "2027-06-30",
                "is_current": "y",
            },
            follow_redirects=True,
        )
        self.assertEqual(r1.status_code, 200)
        self.assertIn(b"2026-27", r1.data)
        r2 = self.client.get("/academic/")
        self.assertEqual(r2.status_code, 200)
