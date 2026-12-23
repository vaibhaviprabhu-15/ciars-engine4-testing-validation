from datetime import date

from flask import Blueprint, render_template, request
from flask_login import current_user
from sqlalchemy import or_

from app.extensions import db
from app.models import (
    StudentGroup,
    Subject,
    TimetableChangeHistory,
    TimetableEntry,
    TimetableException,
)
from app.services.authorization import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_STUDENT, roles_required
from app.services.timetable import build_weekly_grid, get_occurrences_for_date

student_bp = Blueprint("student", __name__, url_prefix="/student")


@student_bp.route("/")
@roles_required(ROLE_STUDENT, ROLE_ADMIN, ROLE_COORDINATOR)
def dashboard():
    profile = current_user.student_profile if current_user.role_name == ROLE_STUDENT else None
    groups = StudentGroup.query.filter_by(is_active=True).order_by(StudentGroup.group_code.asc()).all()

    requested_group_id = request.args.get("student_group_id", type=int)
    if requested_group_id:
        selected_group = db.session.get(StudentGroup, requested_group_id)
    elif profile and profile.student_group:
        selected_group = profile.student_group
    else:
        selected_group = groups[0] if groups else None

    date_str = (request.args.get("date") or "").strip()
    try:
        anchor_date = date.fromisoformat(date_str) if date_str else date.today()
    except ValueError:
        anchor_date = date.today()

    group_id = selected_group.id if selected_group else None
    today = date.today()

    todays_classes = (
        get_occurrences_for_date(today, student_group_id=group_id) if group_id else []
    )
    weekly_grid = (
        build_weekly_grid(anchor_date, student_group_id=group_id)
        if group_id
        else {"week_start": anchor_date, "week_end": anchor_date, "days": [], "hours": [], "break_top_pct": 0, "break_height_pct": 0}
    )

    todays_cancelled = (
        TimetableException.query.filter_by(
            is_active=True,
            student_group_id=group_id,
            exception_type="Cancelled",
            exception_date=today,
        ).all()
        if group_id
        else []
    )

    # Subject -> Assigned Lecturers mapping for this student group
    subject_rows = []
    assigned_lecturer_ids = set()
    if selected_group:
        entries = (
            TimetableEntry.query.filter_by(student_group_id=selected_group.id, is_active=True)
            .order_by(TimetableEntry.day_of_week.asc(), TimetableEntry.start_time.asc())
            .all()
        )
        by_subject: dict[int, dict] = {}
        for e in entries:
            if not e.subject:
                continue
            bucket = by_subject.setdefault(
                e.subject_id,
                {
                    "subject": e.subject,
                    "lecturers": {},
                    "rooms": set(),
                    "slots": [],
                },
            )
            if e.facility:
                bucket["rooms"].add(e.facility.facility_code)
            bucket["slots"].append(
                f"{['Mon','Tue','Wed','Thu','Fri','Sat','Sun'][e.day_of_week]} "
                f"{e.start_time.strftime('%H:%M')}–{e.end_time.strftime('%H:%M')}"
            )
            for link in e.faculty_links:
                u = link.faculty_user
                if u:
                    bucket["lecturers"][u.id] = u
                    assigned_lecturer_ids.add(u.id)

        # Also surface any program/semester subjects not yet scheduled in recurring entries
        cohort_subjects = (
            Subject.query.filter_by(
                program_id=selected_group.program_id,
                semester_number=selected_group.semester_number,
                is_active=True,
            )
            .order_by(Subject.subject_code.asc())
            .all()
        )
        group_exceptions_all = (
            TimetableException.query.filter_by(student_group_id=selected_group.id, is_active=True)
            .order_by(TimetableException.created_at.desc())
            .all()
        )
        for subj in cohort_subjects:
            if subj.id not in by_subject:
                bucket = {
                    "subject": subj,
                    "lecturers": {},
                    "rooms": set(),
                    "slots": [],
                }
                for exc in group_exceptions_all:
                    if exc.subject_id == subj.id:
                        if exc.faculty_user:
                            bucket["lecturers"][exc.faculty_user.id] = exc.faculty_user
                            assigned_lecturer_ids.add(exc.faculty_user.id)
                        if exc.facility:
                            bucket["rooms"].add(exc.facility.facility_code)
                by_subject[subj.id] = bucket

        for bucket in sorted(by_subject.values(), key=lambda x: x["subject"].subject_code):
            subject_rows.append(
                {
                    "subject": bucket["subject"],
                    "lecturers": list(bucket["lecturers"].values()),
                    "rooms": sorted(bucket["rooms"]),
                    "slots": bucket["slots"],
                }
            )

        exceptions_feed = group_exceptions_all
        entry_ids = [e.id for e in TimetableEntry.query.filter_by(student_group_id=selected_group.id).all()]
        exc_ids = [ex.id for ex in group_exceptions_all]
        if entry_ids or exc_ids:
            clauses = []
            if entry_ids:
                clauses.append(TimetableChangeHistory.timetable_entry_id.in_(entry_ids))
            if exc_ids:
                clauses.append(TimetableChangeHistory.exception_id.in_(exc_ids))
            change_history = (
                TimetableChangeHistory.query.filter(or_(*clauses))
                .order_by(TimetableChangeHistory.created_at.desc())
                .limit(20)
                .all()
            )
        else:
            change_history = []
    else:
        exceptions_feed = []
        change_history = []

    return render_template(
        "student/dashboard.html",
        profile=profile,
        groups=groups,
        selected_group=selected_group,
        anchor_date=anchor_date,
        today=today,
        todays_classes=todays_classes,
        todays_cancelled=todays_cancelled,
        weekly_grid=weekly_grid,
        subject_rows=subject_rows,
        assigned_lecturer_count=len(assigned_lecturer_ids),
        exceptions_feed=exceptions_feed,
        change_history=change_history,
    )
