from datetime import date, time

from app.extensions import db
from app.models import (
    AcademicTerm,
    AcademicYear,
    Department,
    Program,
    StudentGroup,
    Subject,
    TimetableEntry,
    TimetableException,
    TimetableWorkingDay,
)


class AcademicFoundationError(ValueError):
    """Validation error for academic foundation records."""


def create_academic_year(
    *, year_label: str, start_date: date, end_date: date, is_current: bool = False
) -> AcademicYear:
    label = year_label.strip()
    if not label:
        raise AcademicFoundationError("Academic year label is required.")
    if end_date <= start_date:
        raise AcademicFoundationError("Academic year end date must be after start date.")
    if AcademicYear.query.filter_by(year_label=label).first():
        raise AcademicFoundationError(f"Academic year '{label}' already exists.")
    if is_current:
        AcademicYear.query.update({"is_current": False})
    year = AcademicYear(
        year_label=label,
        start_date=start_date,
        end_date=end_date,
        is_current=bool(is_current),
        is_active=True,
    )
    db.session.add(year)
    db.session.commit()
    return year


def update_academic_year(
    year: AcademicYear,
    *,
    year_label: str,
    start_date: date,
    end_date: date,
    is_current: bool = False,
    is_active: bool = True,
) -> AcademicYear:
    label = year_label.strip()
    if end_date <= start_date:
        raise AcademicFoundationError("Academic year end date must be after start date.")
    dup = AcademicYear.query.filter(AcademicYear.year_label == label, AcademicYear.id != year.id).first()
    if dup:
        raise AcademicFoundationError(f"Academic year '{label}' already exists.")
    for term in year.terms:
        if term.start_date < start_date or term.end_date > end_date:
            raise AcademicFoundationError(
                f"Existing term '{term.term_code}' falls outside the updated academic year range."
            )
    if is_current:
        AcademicYear.query.filter(AcademicYear.id != year.id).update({"is_current": False})
    year.year_label = label
    year.start_date = start_date
    year.end_date = end_date
    year.is_current = bool(is_current)
    year.is_active = bool(is_active)
    db.session.commit()
    return year


def create_academic_term(
    *,
    academic_year_id: int,
    term_code: str,
    term_name: str,
    start_date: date,
    end_date: date,
    is_current: bool = False,
) -> AcademicTerm:
    year = db.session.get(AcademicYear, academic_year_id)
    if not year:
        raise AcademicFoundationError("Selected academic year does not exist.")
    code = term_code.strip().upper()
    name = term_name.strip()
    if not code or not name:
        raise AcademicFoundationError("Term code and name are required.")
    if end_date <= start_date:
        raise AcademicFoundationError("Term end date must be after start date.")
    if start_date < year.start_date or end_date > year.end_date:
        raise AcademicFoundationError(
            f"Term dates must stay within academic year {year.year_label} ({year.start_date} to {year.end_date})."
        )
    if AcademicTerm.query.filter_by(academic_year_id=year.id, term_code=code).first():
        raise AcademicFoundationError(f"Term code '{code}' already exists in {year.year_label}.")
    if is_current:
        AcademicTerm.query.update({"is_current": False})
    term = AcademicTerm(
        academic_year_id=year.id,
        term_code=code,
        term_name=name,
        start_date=start_date,
        end_date=end_date,
        is_current=bool(is_current),
        is_active=True,
    )
    db.session.add(term)
    db.session.commit()
    return term


def update_academic_term(
    term: AcademicTerm,
    *,
    term_code: str,
    term_name: str,
    start_date: date,
    end_date: date,
    is_current: bool = False,
    is_active: bool = True,
) -> AcademicTerm:
    year = term.academic_year
    code = term_code.strip().upper()
    if end_date <= start_date:
        raise AcademicFoundationError("Term end date must be after start date.")
    if start_date < year.start_date or end_date > year.end_date:
        raise AcademicFoundationError("Term dates must stay within its academic year.")
    dup = AcademicTerm.query.filter(
        AcademicTerm.academic_year_id == year.id,
        AcademicTerm.term_code == code,
        AcademicTerm.id != term.id,
    ).first()
    if dup:
        raise AcademicFoundationError(f"Term code '{code}' already exists in {year.year_label}.")
    if is_current:
        AcademicTerm.query.filter(AcademicTerm.id != term.id).update({"is_current": False})
    term.term_code = code
    term.term_name = term_name.strip()
    term.start_date = start_date
    term.end_date = end_date
    term.is_current = bool(is_current)
    term.is_active = bool(is_active)
    db.session.commit()
    return term


def create_program(
    *,
    department_id: int,
    program_code: str,
    program_name: str,
    duration_semesters: int = 8,
) -> Program:
    if not db.session.get(Department, department_id):
        raise AcademicFoundationError("Selected department does not exist.")
    code = program_code.strip().upper()
    name = program_name.strip()
    if not code or not name:
        raise AcademicFoundationError("Program code and name are required.")
    if duration_semesters <= 0:
        raise AcademicFoundationError("Duration in semesters must be positive.")
    if Program.query.filter_by(program_code=code).first():
        raise AcademicFoundationError(f"Program code '{code}' already exists.")
    prog = Program(
        department_id=department_id,
        program_code=code,
        program_name=name,
        duration_semesters=duration_semesters,
        is_active=True,
    )
    db.session.add(prog)
    db.session.commit()
    return prog


def update_program(
    prog: Program,
    *,
    department_id: int,
    program_code: str,
    program_name: str,
    duration_semesters: int,
    is_active: bool = True,
) -> Program:
    code = program_code.strip().upper()
    if duration_semesters <= 0:
        raise AcademicFoundationError("Duration in semesters must be positive.")
    dup = Program.query.filter(Program.program_code == code, Program.id != prog.id).first()
    if dup:
        raise AcademicFoundationError(f"Program code '{code}' already exists.")
    prog.department_id = department_id
    prog.program_code = code
    prog.program_name = program_name.strip()
    prog.duration_semesters = duration_semesters
    prog.is_active = bool(is_active)
    db.session.commit()
    return prog


def create_student_group(
    *,
    program_id: int,
    academic_year_id: int,
    group_code: str,
    semester_number: int,
    division: str,
    expected_strength: int,
) -> StudentGroup:
    prog = db.session.get(Program, program_id)
    year = db.session.get(AcademicYear, academic_year_id)
    if not prog or not year:
        raise AcademicFoundationError("Program and academic year must exist.")
    if semester_number < 1 or semester_number > prog.duration_semesters:
        raise AcademicFoundationError(
            f"Semester number must be between 1 and {prog.duration_semesters} for {prog.program_code}."
        )
    if expected_strength <= 0:
        raise AcademicFoundationError("Expected strength must be greater than zero.")
    code = group_code.strip().upper()
    div = division.strip().upper()
    if StudentGroup.query.filter_by(group_code=code).first():
        raise AcademicFoundationError(f"Group code '{code}' already exists.")
    if StudentGroup.query.filter_by(
        program_id=program_id,
        academic_year_id=academic_year_id,
        semester_number=semester_number,
        division=div,
    ).first():
        raise AcademicFoundationError(
            f"Student group for {prog.program_code} Sem-{semester_number} Div-{div} already exists in {year.year_label}."
        )
    grp = StudentGroup(
        program_id=program_id,
        academic_year_id=academic_year_id,
        group_code=code,
        semester_number=semester_number,
        division=div,
        expected_strength=expected_strength,
        is_active=True,
    )
    db.session.add(grp)
    db.session.commit()
    return grp


def update_student_group(
    grp: StudentGroup,
    *,
    group_code: str,
    semester_number: int,
    division: str,
    expected_strength: int,
    is_active: bool = True,
) -> StudentGroup:
    prog = grp.program
    if semester_number < 1 or semester_number > prog.duration_semesters:
        raise AcademicFoundationError(
            f"Semester number must be between 1 and {prog.duration_semesters}."
        )
    if expected_strength <= 0:
        raise AcademicFoundationError("Expected strength must be greater than zero.")
    code = group_code.strip().upper()
    div = division.strip().upper()
    dup_code = StudentGroup.query.filter(StudentGroup.group_code == code, StudentGroup.id != grp.id).first()
    if dup_code:
        raise AcademicFoundationError(f"Group code '{code}' already exists.")
    dup_cohort = StudentGroup.query.filter(
        StudentGroup.program_id == grp.program_id,
        StudentGroup.academic_year_id == grp.academic_year_id,
        StudentGroup.semester_number == semester_number,
        StudentGroup.division == div,
        StudentGroup.id != grp.id,
    ).first()
    if dup_cohort:
        raise AcademicFoundationError("Another student group already exists for this cohort.")
    grp.group_code = code
    grp.semester_number = semester_number
    grp.division = div
    grp.expected_strength = expected_strength
    grp.is_active = bool(is_active)
    db.session.commit()
    return grp


def create_subject(
    *,
    department_id: int,
    program_id: int,
    subject_code: str,
    subject_name: str,
    semester_number: int,
    credits: int = 3,
    session_type: str = "Lecture",
) -> Subject:
    prog = db.session.get(Program, program_id)
    if not prog or not db.session.get(Department, department_id):
        raise AcademicFoundationError("Department and program must exist.")
    if semester_number < 1 or semester_number > prog.duration_semesters:
        raise AcademicFoundationError(
            f"Subject semester must be between 1 and {prog.duration_semesters}."
        )
    if credits <= 0:
        raise AcademicFoundationError("Credits must be greater than zero.")
    code = subject_code.strip().upper()
    if Subject.query.filter_by(subject_code=code).first():
        raise AcademicFoundationError(f"Subject code '{code}' already exists.")
    subj = Subject(
        department_id=department_id,
        program_id=program_id,
        subject_code=code,
        subject_name=subject_name.strip(),
        semester_number=semester_number,
        credits=credits,
        session_type=session_type,
        is_active=True,
    )
    db.session.add(subj)
    db.session.commit()
    return subj


def update_subject(
    subj: Subject,
    *,
    department_id: int,
    program_id: int,
    subject_code: str,
    subject_name: str,
    semester_number: int,
    credits: int,
    session_type: str,
    is_active: bool = True,
) -> Subject:
    prog = db.session.get(Program, program_id)
    if not prog:
        raise AcademicFoundationError("Program must exist.")
    if semester_number < 1 or semester_number > prog.duration_semesters:
        raise AcademicFoundationError(
            f"Subject semester must be between 1 and {prog.duration_semesters}."
        )
    if credits <= 0:
        raise AcademicFoundationError("Credits must be greater than zero.")
    code = subject_code.strip().upper()
    dup = Subject.query.filter(Subject.subject_code == code, Subject.id != subj.id).first()
    if dup:
        raise AcademicFoundationError(f"Subject code '{code}' already exists.")
    subj.department_id = department_id
    subj.program_id = program_id
    subj.subject_code = code
    subj.subject_name = subject_name.strip()
    subj.semester_number = semester_number
    subj.credits = credits
    subj.session_type = session_type
    subj.is_active = bool(is_active)
    db.session.commit()
    return subj


def update_working_day(
    day_of_week: int,
    *,
    is_working_day: bool,
    day_start_time: time,
    day_end_time: time,
) -> TimetableWorkingDay:
    row = TimetableWorkingDay.query.filter_by(day_of_week=day_of_week).first()
    if not row:
        raise AcademicFoundationError("Invalid day of week.")
    if day_end_time <= day_start_time:
        raise AcademicFoundationError("Day end time must be after start time.")
    row.is_working_day = bool(is_working_day)
    row.day_start_time = day_start_time
    row.day_end_time = day_end_time
    db.session.commit()
    return row


def delete_academic_year(year: AcademicYear) -> None:
    if year.terms or year.student_groups:
        raise AcademicFoundationError("Cannot delete academic year referenced by terms or student groups.")
    db.session.delete(year)
    db.session.commit()


def delete_academic_term(term: AcademicTerm) -> None:
    if TimetableEntry.query.filter_by(academic_term_id=term.id).count() > 0:
        raise AcademicFoundationError("Cannot delete term referenced by timetable entries.")
    if TimetableException.query.filter_by(academic_term_id=term.id).count() > 0:
        raise AcademicFoundationError("Cannot delete term referenced by timetable exceptions.")
    db.session.delete(term)
    db.session.commit()
