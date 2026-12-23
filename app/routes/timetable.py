import csv
import io
from datetime import date, time

from flask import Blueprint, Response, flash, jsonify, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.extensions import db
from app.models import (
    AcademicTerm,
    AcademicYear,
    Equipment,
    Facility,
    Program,
    Role,
    StudentGroup,
    Subject,
    TimetableChangeHistory,
    TimetableEntry,
    User,
)
from app.services.authorization import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_FACULTY, ROLE_STUDENT, roles_required
from app.services.timetable import (
    TimetableError,
    build_weekly_grid,
    create_timetable_entry,
    create_timetable_exception,
    deactivate_timetable_entry,
    get_occurrences_for_date,
    update_timetable_entry,
)
from app.timetable_forms import TimetableEntryForm, TimetableExceptionForm

timetable_bp = Blueprint("timetable", __name__, url_prefix="/timetable")


def _parse_equipment_reqs() -> list[tuple[int, int]]:
    reqs = []
    for raw_id, raw_qty in zip(
        request.form.getlist("equipment_id"), request.form.getlist("equipment_qty")
    ):
        if raw_id and raw_qty:
            try:
                eid, qty = int(raw_id), int(raw_qty)
                if eid > 0 and qty > 0:
                    reqs.append((eid, qty))
            except ValueError:
                continue
    return reqs


def _faculty_users():
    fac_role = Role.query.filter_by(name=ROLE_FACULTY).first()
    if not fac_role:
        return []
    return User.query.filter_by(role_id=fac_role.id, is_active=True).order_by(User.full_name.asc()).all()


def _populate_entry_form(form: TimetableEntryForm):
    terms = AcademicTerm.query.filter_by(is_active=True).order_by(AcademicTerm.start_date.desc()).all()
    progs = Program.query.filter_by(is_active=True).order_by(Program.program_code.asc()).all()
    groups = StudentGroup.query.filter_by(is_active=True).order_by(StudentGroup.group_code.asc()).all()
    subjects = Subject.query.filter_by(is_active=True).order_by(Subject.subject_code.asc()).all()
    facs = Facility.query.filter_by(is_active=True, operational_status="Operational").order_by(
        Facility.facility_code.asc()
    ).all()
    faculty_list = _faculty_users()

    form.academic_term_id.choices = [(t.id, f"{t.term_code} — {t.term_name}") for t in terms]
    form.program_id.choices = [(p.id, f"{p.program_code} — {p.program_name}") for p in progs]
    form.student_group_id.choices = [(g.id, f"{g.group_code} ({g.display_label}, Str {g.expected_strength})") for g in groups]
    form.subject_id.choices = [(s.id, f"{s.subject_code} — {s.subject_name}") for s in subjects]
    form.facility_id.choices = [(f.id, f"{f.facility_code} — {f.facility_name} (Cap {f.capacity})") for f in facs]
    form.faculty_user_ids.choices = [(u.id, u.full_name) for u in faculty_list]


def _populate_exception_form(form: TimetableExceptionForm):
    terms = AcademicTerm.query.filter_by(is_active=True).order_by(AcademicTerm.start_date.desc()).all()
    groups = StudentGroup.query.filter_by(is_active=True).order_by(StudentGroup.group_code.asc()).all()
    subjects = Subject.query.filter_by(is_active=True).order_by(Subject.subject_code.asc()).all()
    facs = Facility.query.filter_by(is_active=True, operational_status="Operational").order_by(
        Facility.facility_code.asc()
    ).all()
    faculty_list = _faculty_users()

    form.academic_term_id.choices = [(t.id, f"{t.term_code} — {t.term_name}") for t in terms]
    form.student_group_id.choices = [(g.id, f"{g.group_code} ({g.display_label})") for g in groups]
    form.subject_id.choices = [(s.id, f"{s.subject_code} — {s.subject_name}") for s in subjects]
    form.facility_id.choices = [(0, "— Keep Original / None —")] + [
        (f.id, f"{f.facility_code} — {f.facility_name} (Cap {f.capacity})") for f in facs
    ]
    form.faculty_user_id.choices = [(0, "— Keep Original / None —")] + [
        (u.id, u.full_name) for u in faculty_list
    ]


@timetable_bp.route("/")
@login_required
def index():
    year_id = request.args.get("academic_year_id", type=int)
    term_id = request.args.get("academic_term_id", type=int)
    program_id = request.args.get("program_id", type=int)
    group_id = request.args.get("student_group_id", type=int)
    if (
        current_user.role_name == ROLE_STUDENT
        and not group_id
        and not program_id
        and current_user.student_profile
        and current_user.student_profile.student_group_id
    ):
        group_id = current_user.student_profile.student_group_id
        program_id = current_user.student_profile.program_id
    view_mode = (request.args.get("view") or "weekly").strip()
    date_str = (request.args.get("date") or "").strip()

    try:
        anchor_date = date.fromisoformat(date_str) if date_str else date.today()
    except ValueError:
        anchor_date = date.today()

    faculty_scope_id = current_user.id if current_user.role_name == ROLE_FACULTY else None

    weekly_grid = build_weekly_grid(
        anchor_date,
        academic_term_id=term_id,
        program_id=program_id,
        student_group_id=group_id,
        faculty_user_id=faculty_scope_id,
    )
    daily_occurrences = get_occurrences_for_date(
        anchor_date,
        academic_term_id=term_id,
        program_id=program_id,
        student_group_id=group_id,
        faculty_user_id=faculty_scope_id,
    )

    years = AcademicYear.query.order_by(AcademicYear.start_date.desc()).all()
    terms_q = AcademicTerm.query
    if year_id:
        terms_q = terms_q.filter_by(academic_year_id=year_id)
    terms = terms_q.order_by(AcademicTerm.start_date.desc()).all()
    programs = Program.query.filter_by(is_active=True).order_by(Program.program_code.asc()).all()
    groups_q = StudentGroup.query.filter_by(is_active=True)
    if program_id:
        groups_q = groups_q.filter_by(program_id=program_id)
    groups = groups_q.order_by(StudentGroup.group_code.asc()).all()

    recent_history = TimetableChangeHistory.query.order_by(
        TimetableChangeHistory.created_at.desc()
    ).limit(10).all()

    recurring_entries_q = TimetableEntry.query.filter_by(is_active=True)
    if term_id:
        recurring_entries_q = recurring_entries_q.filter_by(academic_term_id=term_id)
    if program_id:
        recurring_entries_q = recurring_entries_q.filter_by(program_id=program_id)
    if group_id:
        recurring_entries_q = recurring_entries_q.filter_by(student_group_id=group_id)
    recurring_entries = recurring_entries_q.order_by(
        TimetableEntry.day_of_week.asc(), TimetableEntry.start_time.asc()
    ).all()
    if faculty_scope_id:
        recurring_entries = [
            e for e in recurring_entries if any(l.faculty_user_id == faculty_scope_id for l in e.faculty_links)
        ]

    return render_template(
        "timetable/index.html",
        weekly_grid=weekly_grid,
        daily_occurrences=daily_occurrences,
        recurring_entries=recurring_entries,
        recent_history=recent_history,
        years=years,
        terms=terms,
        programs=programs,
        groups=groups,
        year_id=year_id,
        term_id=term_id,
        program_id=program_id,
        group_id=group_id,
        view_mode=view_mode,
        anchor_date=anchor_date,
    )


@timetable_bp.route("/export.csv")
@login_required
def export_csv():
    term_id = request.args.get("academic_term_id", type=int)
    program_id = request.args.get("program_id", type=int)
    group_id = request.args.get("student_group_id", type=int)
    if (
        current_user.role_name == ROLE_STUDENT
        and not group_id
        and current_user.student_profile
        and current_user.student_profile.student_group_id
    ):
        group_id = current_user.student_profile.student_group_id
    date_str = (request.args.get("date") or "").strip()
    try:
        anchor_date = date.fromisoformat(date_str) if date_str else date.today()
    except ValueError:
        anchor_date = date.today()

    faculty_scope_id = current_user.id if current_user.role_name == ROLE_FACULTY else None
    grid = build_weekly_grid(
        anchor_date,
        academic_term_id=term_id,
        program_id=program_id,
        student_group_id=group_id,
        faculty_user_id=faculty_scope_id,
    )

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Date", "Day", "Start Time", "End Time", "Subject", "Group", "Facility", "Faculty", "Type", "Status"])
    for day in grid["days"]:
        for occ in day["occurrences"]:
            writer.writerow([
                day["date"].isoformat(),
                day["day_name"],
                occ["start_time"].strftime("%H:%M"),
                occ["end_time"].strftime("%H:%M"),
                f"{occ['subject'].subject_code} - {occ['subject'].subject_name}" if occ["subject"] else "",
                occ["student_group"].group_code if occ["student_group"] else "",
                occ["facility"].facility_code if occ["facility"] else "",
                ", ".join(occ["faculty_names"]),
                occ["session_kind"],
                occ["badge"],
            ])

    return Response(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=ciars_timetable_{anchor_date.isoformat()}.csv"},
    )


@timetable_bp.route("/entries/new", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def entry_create():
    form = TimetableEntryForm()
    _populate_entry_form(form)
    equipment_items = Equipment.query.filter_by(is_active=True).order_by(Equipment.equipment_name.asc()).all()

    if request.method == "GET":
        form.start_time.data = time(9, 0)
        form.end_time.data = time(10, 0)
        current_term = AcademicTerm.query.filter_by(is_current=True).first()
        if current_term:
            form.academic_term_id.data = current_term.id
            form.effective_start_date.data = current_term.start_date
            form.effective_end_date.data = current_term.end_date

    if form.validate_on_submit():
        eq_reqs = _parse_equipment_reqs()
        try:
            entry = create_timetable_entry(
                academic_term_id=form.academic_term_id.data,
                program_id=form.program_id.data,
                student_group_id=form.student_group_id.data,
                subject_id=form.subject_id.data,
                facility_id=form.facility_id.data,
                day_of_week=form.day_of_week.data,
                start_time=form.start_time.data,
                end_time=form.end_time.data,
                effective_start_date=form.effective_start_date.data,
                effective_end_date=form.effective_end_date.data,
                faculty_user_ids=form.faculty_user_ids.data,
                equipment_reqs=eq_reqs,
                session_kind=form.session_kind.data,
                notes=form.notes.data,
                actor_id=current_user.id,
            )
            flash(f"Timetable entry #{entry.id} scheduled.", "success")
            return redirect(url_for("timetable.index"))
        except TimetableError as exc:
            flash(str(exc), "danger")
    return render_template(
        "timetable/entry_form.html", form=form, equipment_items=equipment_items, title="Schedule Recurring Session"
    )


@timetable_bp.route("/entries/<int:entry_id>/edit", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def entry_edit(entry_id: int):
    entry = db.get_or_404(TimetableEntry, entry_id)
    form = TimetableEntryForm(obj=entry)
    _populate_entry_form(form)
    equipment_items = Equipment.query.filter_by(is_active=True).order_by(Equipment.equipment_name.asc()).all()

    if request.method == "GET":
        form.faculty_user_ids.data = [l.faculty_user_id for l in entry.faculty_links]
        form.version.data = str(entry.version)

    if form.validate_on_submit():
        eq_reqs = _parse_equipment_reqs()
        try:
            expected_v = int(form.version.data or entry.version)
            update_timetable_entry(
                entry,
                expected_version=expected_v,
                facility_id=form.facility_id.data,
                day_of_week=form.day_of_week.data,
                start_time=form.start_time.data,
                end_time=form.end_time.data,
                effective_start_date=form.effective_start_date.data,
                effective_end_date=form.effective_end_date.data,
                faculty_user_ids=form.faculty_user_ids.data,
                equipment_reqs=eq_reqs,
                session_kind=form.session_kind.data,
                notes=form.notes.data,
                actor_id=current_user.id,
            )
            flash(f"Timetable entry #{entry.id} updated.", "success")
            return redirect(url_for("timetable.index"))
        except (TimetableError, ValueError) as exc:
            flash(str(exc), "danger")

    return render_template(
        "timetable/entry_form.html",
        form=form,
        entry=entry,
        equipment_items=equipment_items,
        title=f"Edit Timetable Entry #{entry.id}",
    )


@timetable_bp.route("/entries/<int:entry_id>/deactivate", methods=["POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def entry_deactivate(entry_id: int):
    entry = db.get_or_404(TimetableEntry, entry_id)
    deactivate_timetable_entry(entry, actor_id=current_user.id)
    flash(f"Timetable entry #{entry.id} deactivated.", "info")
    return redirect(url_for("timetable.index"))


@timetable_bp.route("/entries/<int:entry_id>/exceptions/new", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def entry_exception_create(entry_id: int):
    entry = db.get_or_404(TimetableEntry, entry_id)
    form = TimetableExceptionForm()
    _populate_exception_form(form)
    if request.method == "GET":
        form.academic_term_id.data = entry.academic_term_id
        form.student_group_id.data = entry.student_group_id
        form.subject_id.data = entry.subject_id
        form.facility_id.data = entry.facility_id
        form.start_time.data = entry.start_time
        form.end_time.data = entry.end_time

    if form.validate_on_submit():
        try:
            exc = create_timetable_exception(
                exception_type=form.exception_type.data,
                academic_term_id=entry.academic_term_id,
                student_group_id=entry.student_group_id,
                subject_id=entry.subject_id,
                exception_date=form.exception_date.data,
                reason=form.reason.data,
                timetable_entry_id=entry.id,
                replacement_date=form.replacement_date.data,
                facility_id=form.facility_id.data or None,
                start_time=form.start_time.data,
                end_time=form.end_time.data,
                faculty_user_id=form.faculty_user_id.data or None,
                actor_id=current_user.id,
            )
            flash(f"{exc.exception_type} exception logged for {exc.effective_date}.", "success")
            return redirect(url_for("timetable.index", date=exc.effective_date.isoformat()))
        except TimetableError as err:
            flash(str(err), "danger")
    return render_template("timetable/exception_form.html", form=form, entry=entry, title="Add Entry Exception")


@timetable_bp.route("/exceptions/new", methods=["GET", "POST"])
@roles_required(ROLE_ADMIN, ROLE_COORDINATOR)
def exception_create():
    form = TimetableExceptionForm()
    _populate_exception_form(form)
    if request.method == "GET":
        form.exception_type.data = "Additional"

    if form.validate_on_submit():
        try:
            exc = create_timetable_exception(
                exception_type=form.exception_type.data,
                academic_term_id=form.academic_term_id.data,
                student_group_id=form.student_group_id.data,
                subject_id=form.subject_id.data,
                exception_date=form.exception_date.data,
                reason=form.reason.data,
                replacement_date=form.replacement_date.data,
                facility_id=form.facility_id.data or None,
                start_time=form.start_time.data,
                end_time=form.end_time.data,
                faculty_user_id=form.faculty_user_id.data or None,
                actor_id=current_user.id,
            )
            flash(f"One-off {exc.exception_type} session scheduled on {exc.effective_date}.", "success")
            return redirect(url_for("timetable.index", date=exc.effective_date.isoformat()))
        except TimetableError as err:
            flash(str(err), "danger")
    return render_template("timetable/exception_form.html", form=form, title="Add One-Off / Additional Session")


# --- Dynamic Dependent Dropdown JSON APIs ---


@timetable_bp.route("/api/program-data/<int:program_id>")
@login_required
def api_program_data(program_id: int):
    groups = StudentGroup.query.filter_by(program_id=program_id, is_active=True).order_by(
        StudentGroup.group_code.asc()
    ).all()
    subjects = Subject.query.filter_by(program_id=program_id, is_active=True).order_by(
        Subject.subject_code.asc()
    ).all()
    return jsonify(
        {
            "groups": [
                {"id": g.id, "label": f"{g.group_code} ({g.display_label}, Str {g.expected_strength})"}
                for g in groups
            ],
            "subjects": [
                {"id": s.id, "label": f"{s.subject_code} — {s.subject_name}", "session_type": s.session_type}
                for s in subjects
            ],
        }
    )


@timetable_bp.route("/api/year-terms/<int:year_id>")
@login_required
def api_year_terms(year_id: int):
    terms = AcademicTerm.query.filter_by(academic_year_id=year_id, is_active=True).order_by(
        AcademicTerm.start_date.asc()
    ).all()
    return jsonify(
        {
            "terms": [
                {
                    "id": t.id,
                    "label": f"{t.term_code} — {t.term_name}",
                    "start_date": t.start_date.isoformat(),
                    "end_date": t.end_date.isoformat(),
                }
                for t in terms
            ]
        }
    )
