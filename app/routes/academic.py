from flask import Blueprint, flash, redirect, render_template, request, url_for

from app.academic_forms import (
    AcademicTermForm,
    AcademicYearForm,
    ProgramForm,
    StudentGroupForm,
    SubjectForm,
    WorkingDayForm,
)
from app.extensions import db
from app.models import (
    AcademicTerm,
    AcademicYear,
    Department,
    Program,
    StudentGroup,
    Subject,
    TimetableWorkingDay,
)
from app.services.academic_foundation import (
    AcademicFoundationError,
    create_academic_term,
    create_academic_year,
    create_program,
    create_student_group,
    create_subject,
    delete_academic_term,
    delete_academic_year,
    update_academic_term,
    update_academic_year,
    update_program,
    update_student_group,
    update_subject,
    update_working_day,
)
from app.services.authorization import ROLE_ADMIN, ROLE_COORDINATOR, roles_required
from app.services.setup import seed_working_days

academic_bp = Blueprint("academic", __name__, url_prefix="/academic")


@academic_bp.route("/")
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def overview():
    return render_template(
        "academic/overview.html",
        year_count=AcademicYear.query.count(),
        term_count=AcademicTerm.query.count(),
        program_count=Program.query.count(),
        group_count=StudentGroup.query.count(),
        subject_count=Subject.query.count(),
        working_days=TimetableWorkingDay.query.order_by(TimetableWorkingDay.day_of_week.asc()).all(),
    )


# --- Academic Years ---


@academic_bp.route("/years", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def years():
    form = AcademicYearForm()
    if form.validate_on_submit():
        try:
            yr = create_academic_year(
                year_label=form.year_label.data,
                start_date=form.start_date.data,
                end_date=form.end_date.data,
                is_current=form.is_current.data,
            )
            flash(f"Academic year '{yr.year_label}' created.", "success")
            return redirect(url_for("academic.years"))
        except AcademicFoundationError as exc:
            flash(str(exc), "danger")
    items = AcademicYear.query.order_by(AcademicYear.start_date.desc()).all()
    return render_template("academic/years.html", years=items, form=form)


@academic_bp.route("/years/<int:year_id>/edit", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def year_edit(year_id: int):
    yr = db.get_or_404(AcademicYear, year_id)
    form = AcademicYearForm(obj=yr)
    if form.validate_on_submit():
        try:
            update_academic_year(
                yr,
                year_label=form.year_label.data,
                start_date=form.start_date.data,
                end_date=form.end_date.data,
                is_current=form.is_current.data,
                is_active=form.is_active.data,
            )
            flash(f"Academic year '{yr.year_label}' updated.", "success")
            return redirect(url_for("academic.years"))
        except AcademicFoundationError as exc:
            flash(str(exc), "danger")
    return render_template("academic/year_edit.html", form=form, year=yr)


@academic_bp.route("/years/<int:year_id>/delete", methods=["POST"])
@roles_required(ROLE_ADMIN)
def year_delete(year_id: int):
    yr = db.get_or_404(AcademicYear, year_id)
    try:
        label = yr.year_label
        delete_academic_year(yr)
        flash(f"Academic year '{label}' deleted.", "info")
    except AcademicFoundationError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("academic.years"))


# --- Academic Terms ---


@academic_bp.route("/terms", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def terms():
    form = AcademicTermForm()
    all_years = AcademicYear.query.order_by(AcademicYear.start_date.desc()).all()
    form.academic_year_id.choices = [(y.id, y.year_label) for y in all_years]
    if form.validate_on_submit():
        try:
            term = create_academic_term(
                academic_year_id=form.academic_year_id.data,
                term_code=form.term_code.data,
                term_name=form.term_name.data,
                start_date=form.start_date.data,
                end_date=form.end_date.data,
                is_current=form.is_current.data,
            )
            flash(f"Academic term '{term.term_code}' created.", "success")
            return redirect(url_for("academic.terms"))
        except AcademicFoundationError as exc:
            flash(str(exc), "danger")
    items = AcademicTerm.query.order_by(AcademicTerm.start_date.desc()).all()
    return render_template("academic/terms.html", terms=items, form=form)


@academic_bp.route("/terms/<int:term_id>/edit", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def term_edit(term_id: int):
    term = db.get_or_404(AcademicTerm, term_id)
    form = AcademicTermForm(obj=term)
    form.academic_year_id.choices = [(term.academic_year_id, term.academic_year.year_label)]
    if form.validate_on_submit():
        try:
            update_academic_term(
                term,
                term_code=form.term_code.data,
                term_name=form.term_name.data,
                start_date=form.start_date.data,
                end_date=form.end_date.data,
                is_current=form.is_current.data,
                is_active=form.is_active.data,
            )
            flash(f"Term '{term.term_code}' updated.", "success")
            return redirect(url_for("academic.terms"))
        except AcademicFoundationError as exc:
            flash(str(exc), "danger")
    return render_template("academic/term_edit.html", form=form, term=term)


@academic_bp.route("/terms/<int:term_id>/delete", methods=["POST"])
@roles_required(ROLE_ADMIN)
def term_delete(term_id: int):
    term = db.get_or_404(AcademicTerm, term_id)
    try:
        code = term.term_code
        delete_academic_term(term)
        flash(f"Term '{code}' deleted.", "info")
    except AcademicFoundationError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("academic.terms"))


# --- Programs ---


@academic_bp.route("/programs", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def programs():
    form = ProgramForm()
    depts = Department.query.filter_by(is_active=True).order_by(Department.code.asc()).all()
    form.department_id.choices = [(d.id, f"{d.code} — {d.name}") for d in depts]
    if form.validate_on_submit():
        try:
            prog = create_program(
                department_id=form.department_id.data,
                program_code=form.program_code.data,
                program_name=form.program_name.data,
                duration_semesters=form.duration_semesters.data,
            )
            flash(f"Program '{prog.program_code}' created.", "success")
            return redirect(url_for("academic.programs"))
        except AcademicFoundationError as exc:
            flash(str(exc), "danger")
    items = Program.query.order_by(Program.program_code.asc()).all()
    return render_template("academic/programs.html", programs=items, form=form)


@academic_bp.route("/programs/<int:program_id>/edit", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def program_edit(program_id: int):
    prog = db.get_or_404(Program, program_id)
    form = ProgramForm(obj=prog)
    depts = Department.query.order_by(Department.code.asc()).all()
    form.department_id.choices = [(d.id, f"{d.code} — {d.name}") for d in depts]
    if form.validate_on_submit():
        try:
            update_program(
                prog,
                department_id=form.department_id.data,
                program_code=form.program_code.data,
                program_name=form.program_name.data,
                duration_semesters=form.duration_semesters.data,
                is_active=form.is_active.data,
            )
            flash(f"Program '{prog.program_code}' updated.", "success")
            return redirect(url_for("academic.programs"))
        except AcademicFoundationError as exc:
            flash(str(exc), "danger")
    return render_template("academic/program_edit.html", form=form, program=prog)


# --- Student Groups ---


@academic_bp.route("/groups", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def groups():
    form = StudentGroupForm()
    progs = Program.query.filter_by(is_active=True).order_by(Program.program_code.asc()).all()
    yrs = AcademicYear.query.order_by(AcademicYear.start_date.desc()).all()
    form.program_id.choices = [(p.id, f"{p.program_code} — {p.program_name}") for p in progs]
    form.academic_year_id.choices = [(y.id, y.year_label) for y in yrs]

    if form.validate_on_submit():
        try:
            grp = create_student_group(
                program_id=form.program_id.data,
                academic_year_id=form.academic_year_id.data,
                group_code=form.group_code.data,
                semester_number=form.semester_number.data,
                division=form.division.data,
                expected_strength=form.expected_strength.data,
            )
            flash(f"Student group '{grp.group_code}' created.", "success")
            return redirect(url_for("academic.groups"))
        except AcademicFoundationError as exc:
            flash(str(exc), "danger")
    items = StudentGroup.query.order_by(StudentGroup.group_code.asc()).all()
    return render_template("academic/groups.html", groups=items, form=form)


@academic_bp.route("/groups/<int:group_id>/edit", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def group_edit(group_id: int):
    grp = db.get_or_404(StudentGroup, group_id)
    form = StudentGroupForm(obj=grp)
    form.program_id.choices = [(grp.program_id, grp.program.program_code)]
    form.academic_year_id.choices = [(grp.academic_year_id, grp.academic_year.year_label)]
    if form.validate_on_submit():
        try:
            update_student_group(
                grp,
                group_code=form.group_code.data,
                semester_number=form.semester_number.data,
                division=form.division.data,
                expected_strength=form.expected_strength.data,
                is_active=form.is_active.data,
            )
            flash(f"Student group '{grp.group_code}' updated.", "success")
            return redirect(url_for("academic.groups"))
        except AcademicFoundationError as exc:
            flash(str(exc), "danger")
    return render_template("academic/group_edit.html", form=form, group=grp)


# --- Subjects ---


@academic_bp.route("/subjects", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def subjects():
    form = SubjectForm()
    depts = Department.query.filter_by(is_active=True).order_by(Department.code.asc()).all()
    progs = Program.query.filter_by(is_active=True).order_by(Program.program_code.asc()).all()
    form.department_id.choices = [(d.id, f"{d.code} — {d.name}") for d in depts]
    form.program_id.choices = [(p.id, f"{p.program_code} — {p.program_name}") for p in progs]

    if form.validate_on_submit():
        try:
            subj = create_subject(
                department_id=form.department_id.data,
                program_id=form.program_id.data,
                subject_code=form.subject_code.data,
                subject_name=form.subject_name.data,
                semester_number=form.semester_number.data,
                credits=form.credits.data,
                session_type=form.session_type.data,
            )
            flash(f"Subject '{subj.subject_code}' created.", "success")
            return redirect(url_for("academic.subjects"))
        except AcademicFoundationError as exc:
            flash(str(exc), "danger")
    items = Subject.query.order_by(Subject.subject_code.asc()).all()
    return render_template("academic/subjects.html", subjects=items, form=form)


@academic_bp.route("/subjects/<int:subject_id>/edit", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def subject_edit(subject_id: int):
    subj = db.get_or_404(Subject, subject_id)
    form = SubjectForm(obj=subj)
    depts = Department.query.order_by(Department.code.asc()).all()
    progs = Program.query.order_by(Program.program_code.asc()).all()
    form.department_id.choices = [(d.id, f"{d.code} — {d.name}") for d in depts]
    form.program_id.choices = [(p.id, f"{p.program_code} — {p.program_name}") for p in progs]
    if form.validate_on_submit():
        try:
            update_subject(
                subj,
                department_id=form.department_id.data,
                program_id=form.program_id.data,
                subject_code=form.subject_code.data,
                subject_name=form.subject_name.data,
                semester_number=form.semester_number.data,
                credits=form.credits.data,
                session_type=form.session_type.data,
                is_active=form.is_active.data,
            )
            flash(f"Subject '{subj.subject_code}' updated.", "success")
            return redirect(url_for("academic.subjects"))
        except AcademicFoundationError as exc:
            flash(str(exc), "danger")
    return render_template("academic/subject_edit.html", form=form, subject=subj)


# --- Working Days ---


@academic_bp.route("/working-days", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def working_days():
    days = TimetableWorkingDay.query.order_by(TimetableWorkingDay.day_of_week.asc()).all()
    if not days:
        seed_working_days()
        db.session.commit()
        days = TimetableWorkingDay.query.order_by(TimetableWorkingDay.day_of_week.asc()).all()

    if request.method == "POST":
        dow = request.form.get("day_of_week", type=int)
        form = WorkingDayForm()
        if form.validate_on_submit() and dow is not None:
            try:
                row = update_working_day(
                    dow,
                    is_working_day=form.is_working_day.data,
                    day_start_time=form.day_start_time.data,
                    day_end_time=form.day_end_time.data,
                )
                flash(f"Updated working hours for {row.day_name}.", "success")
            except AcademicFoundationError as exc:
                flash(str(exc), "danger")
        else:
            flash("Invalid working day settings.", "danger")
        return redirect(url_for("academic.working_days"))

    forms_by_dow = {
        d.day_of_week: WorkingDayForm(
            is_working_day=d.is_working_day,
            day_start_time=d.day_start_time,
            day_end_time=d.day_end_time,
        )
        for d in days
    }
    return render_template("academic/working_days.html", days=days, forms_by_dow=forms_by_dow)
