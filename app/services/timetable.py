from datetime import date, time, timedelta

from sqlalchemy import or_

from app.extensions import db
from app.models import (
    AcademicTerm,
    Allocation,
    Equipment,
    Facility,
    FacilityEquipment,
    MaintenanceRecord,
    Program,
    StudentGroup,
    Subject,
    TimetableChangeHistory,
    TimetableEntry,
    TimetableEntryEquipment,
    TimetableEntryFaculty,
    TimetableException,
    TimetableWorkingDay,
    User,
)
from app.models.maintenance import OPEN_MAINTENANCE_STATUSES


class TimetableError(ValueError):
    """Domain validation or clash error for timetable scheduling."""


def _times_overlap(s1: time, e1: time, s2: time, e2: time) -> bool:
    return s1 < e2 and e1 > s2


def _dates_overlap(a1: date, a2: date, b1: date, b2: date) -> bool:
    return a1 <= b2 and a2 >= b1


def _apply_row_lock(query):
    if db.engine.dialect.name == "mysql":
        return query.with_for_update()
    return query


def _check_working_day(day_of_week: int, start_time: time, end_time: time) -> None:
    wd = TimetableWorkingDay.query.filter_by(day_of_week=day_of_week).first()
    if wd:
        if not wd.is_working_day:
            raise TimetableError(f"{wd.day_name} is configured as a non-working day.")
        if start_time < wd.day_start_time or end_time > wd.day_end_time:
            raise TimetableError(
                f"Session time {start_time.strftime('%H:%M')}–{end_time.strftime('%H:%M')} "
                f"is outside {wd.day_name} working hours "
                f"({wd.day_start_time.strftime('%H:%M')}–{wd.day_end_time.strftime('%H:%M')})."
            )


def _check_facility_for_timetable(
    facility: Facility,
    student_group: StudentGroup,
    equipment_reqs: list[tuple[int, int]] | None = None,
) -> None:
    if not facility or not facility.is_active:
        raise TimetableError("Selected facility is inactive or does not exist.")
    if not facility.department or not facility.department.is_active:
        raise TimetableError("Facility's owning department is inactive.")
    if facility.operational_status != "Operational":
        raise TimetableError(f"Facility '{facility.facility_code}' is '{facility.operational_status}'.")
    open_maint = facility.maintenance_records.filter(
        MaintenanceRecord.status.in_(OPEN_MAINTENANCE_STATUSES)
    ).count()
    if open_maint > 0:
        raise TimetableError(f"Facility '{facility.facility_code}' has open maintenance tickets.")
    if facility.capacity < student_group.expected_strength:
        raise TimetableError(
            f"Facility capacity ({facility.capacity}) is smaller than student group strength ({student_group.expected_strength})."
        )
    if equipment_reqs:
        assigned = {fe.equipment_id: fe for fe in facility.equipment_assignments}
        for eq_id, qty in equipment_reqs:
            fe = assigned.get(eq_id)
            eq = db.session.get(Equipment, eq_id)
            eq_name = eq.equipment_name if eq else f"Equipment #{eq_id}"
            if not eq or not eq.is_active or eq.condition_status in ("Out of Service", "Needs Repair"):
                raise TimetableError(f"Required equipment '{eq_name}' is not in healthy operational condition.")
            if not fe or fe.quantity < qty:
                have = fe.quantity if fe else 0
                raise TimetableError(
                    f"Facility '{facility.facility_code}' has {have} unit(s) of '{eq_name}' (requires {qty})."
                )


def _entry_faculty_ids(entry: TimetableEntry) -> set[int]:
    return {link.faculty_user_id for link in entry.faculty_links}


def get_occurrences_for_date(
    target_date: date,
    *,
    academic_term_id: int | None = None,
    program_id: int | None = None,
    student_group_id: int | None = None,
    facility_id: int | None = None,
    faculty_user_id: int | None = None,
) -> list[dict]:
    """Resolve all effective timetable occurrences on a specific calendar date."""
    dow = target_date.weekday()
    entries_q = TimetableEntry.query.filter(
        TimetableEntry.is_active.is_(True),
        TimetableEntry.day_of_week == dow,
        TimetableEntry.effective_start_date <= target_date,
        TimetableEntry.effective_end_date >= target_date,
    )
    if academic_term_id:
        entries_q = entries_q.filter(TimetableEntry.academic_term_id == academic_term_id)
    if program_id:
        entries_q = entries_q.filter(TimetableEntry.program_id == program_id)
    if student_group_id:
        entries_q = entries_q.filter(TimetableEntry.student_group_id == student_group_id)

    recurring_entries = entries_q.all()

    # Exceptions suppressing recurring entries on target_date
    suppressed_entry_ids = {
        exc.timetable_entry_id
        for exc in TimetableException.query.filter(
            TimetableException.is_active.is_(True),
            TimetableException.timetable_entry_id.isnot(None),
            TimetableException.exception_date == target_date,
            TimetableException.exception_type.in_(("Cancelled", "Replacement")),
        ).all()
    }

    occurrences: list[dict] = []

    for entry in recurring_entries:
        if entry.id in suppressed_entry_ids:
            continue
        fac_ids = _entry_faculty_ids(entry)
        if facility_id and entry.facility_id != facility_id:
            continue
        if faculty_user_id and faculty_user_id not in fac_ids:
            continue
        occurrences.append(
            {
                "kind": "recurring",
                "entry_id": entry.id,
                "exception_id": None,
                "date": target_date,
                "start_time": entry.start_time,
                "end_time": entry.end_time,
                "facility_id": entry.facility_id,
                "facility": entry.facility,
                "student_group_id": entry.student_group_id,
                "student_group": entry.student_group,
                "program_id": entry.program_id,
                "program": entry.program,
                "subject_id": entry.subject_id,
                "subject": entry.subject,
                "academic_term_id": entry.academic_term_id,
                "faculty_ids": fac_ids,
                "faculty_names": [l.faculty_user.full_name for l in entry.faculty_links if l.faculty_user],
                "session_kind": entry.session_kind,
                "notes": entry.notes,
                "badge": "Regular",
            }
        )

    # Replacement or Additional exceptions landing on target_date
    exc_q = TimetableException.query.filter(
        TimetableException.is_active.is_(True),
        TimetableException.exception_type.in_(("Replacement", "Additional")),
        or_(
            TimetableException.replacement_date == target_date,
            (TimetableException.replacement_date.is_(None) & (TimetableException.exception_date == target_date)),
        ),
    )
    if academic_term_id:
        exc_q = exc_q.filter(TimetableException.academic_term_id == academic_term_id)
    if student_group_id:
        exc_q = exc_q.filter(TimetableException.student_group_id == student_group_id)

    for exc in exc_q.all():
        if exc.effective_date != target_date:
            continue
        parent = exc.timetable_entry
        occ_facility = exc.facility or (parent.facility if parent else None)
        occ_facility_id = occ_facility.id if occ_facility else None
        occ_start = exc.start_time or (parent.start_time if parent else None)
        occ_end = exc.end_time or (parent.end_time if parent else None)
        if not occ_facility_id or not occ_start or not occ_end:
            continue
        if exc.faculty_user_id:
            fac_ids = {exc.faculty_user_id}
            fac_names = [exc.faculty_user.full_name] if exc.faculty_user else []
        elif parent:
            fac_ids = _entry_faculty_ids(parent)
            fac_names = [l.faculty_user.full_name for l in parent.faculty_links if l.faculty_user]
        else:
            fac_ids = set()
            fac_names = []

        if program_id and exc.student_group and exc.student_group.program_id != program_id:
            continue
        if facility_id and occ_facility_id != facility_id:
            continue
        if faculty_user_id and faculty_user_id not in fac_ids:
            continue

        occurrences.append(
            {
                "kind": exc.exception_type.lower(),
                "entry_id": exc.timetable_entry_id,
                "exception_id": exc.id,
                "date": target_date,
                "start_time": occ_start,
                "end_time": occ_end,
                "facility_id": occ_facility_id,
                "facility": occ_facility,
                "student_group_id": exc.student_group_id,
                "student_group": exc.student_group,
                "program_id": exc.student_group.program_id if exc.student_group else None,
                "program": exc.student_group.program if exc.student_group else None,
                "subject_id": exc.subject_id,
                "subject": exc.subject,
                "academic_term_id": exc.academic_term_id,
                "faculty_ids": fac_ids,
                "faculty_names": fac_names,
                "session_kind": exc.subject.session_type if exc.subject else "Lecture",
                "notes": exc.reason,
                "badge": exc.exception_type,
            }
        )

    occurrences.sort(key=lambda o: (o["start_time"], o["facility"].facility_code if o["facility"] else ""))
    return occurrences


def get_facility_timetable_occurrences(facility_id: int, target_date: date) -> list[dict]:
    """Return active timetable occurrences occupying a facility on target_date."""
    return get_occurrences_for_date(target_date, facility_id=facility_id)


def _check_clashes_for_recurring(
    *,
    exclude_entry_id: int | None,
    day_of_week: int,
    start_time: time,
    end_time: time,
    effective_start_date: date,
    effective_end_date: date,
    facility_id: int,
    student_group_id: int,
    faculty_ids: set[int],
) -> None:
    # 1. Check against active recurring entries on same day_of_week and overlapping date range
    others = TimetableEntry.query.filter(
        TimetableEntry.is_active.is_(True),
        TimetableEntry.day_of_week == day_of_week,
        TimetableEntry.effective_start_date <= effective_end_date,
        TimetableEntry.effective_end_date >= effective_start_date,
    )
    if exclude_entry_id:
        others = others.filter(TimetableEntry.id != exclude_entry_id)

    for other in others.all():
        if not _times_overlap(start_time, end_time, other.start_time, other.end_time):
            continue
        if other.facility_id == facility_id:
            raise TimetableError(
                f"Facility clash with {other.subject.subject_code} ({other.start_time.strftime('%H:%M')}–{other.end_time.strftime('%H:%M')})."
            )
        if other.student_group_id == student_group_id:
            raise TimetableError(
                f"Student group clash with {other.subject.subject_code} ({other.start_time.strftime('%H:%M')}–{other.end_time.strftime('%H:%M')})."
            )
        other_fac = _entry_faculty_ids(other)
        overlap_fac = faculty_ids & other_fac
        if overlap_fac:
            u = db.session.get(User, next(iter(overlap_fac)))
            fname = u.full_name if u else "Faculty"
            raise TimetableError(
                f"Faculty clash for {fname} with {other.subject.subject_code} ({other.start_time.strftime('%H:%M')}–{other.end_time.strftime('%H:%M')})."
            )

    # 2. Check against dated exceptions (Replacement / Additional) falling in [effective_start_date, effective_end_date] on same day_of_week
    excs = TimetableException.query.filter(
        TimetableException.is_active.is_(True),
        TimetableException.exception_type.in_(("Replacement", "Additional")),
    ).all()
    for exc in excs:
        eff_d = exc.effective_date
        if not (effective_start_date <= eff_d <= effective_end_date) or eff_d.weekday() != day_of_week:
            continue
        parent = exc.timetable_entry
        occ_fac_id = exc.facility_id or (parent.facility_id if parent else None)
        occ_start = exc.start_time or (parent.start_time if parent else None)
        occ_end = exc.end_time or (parent.end_time if parent else None)
        if not occ_start or not occ_end or not _times_overlap(start_time, end_time, occ_start, occ_end):
            continue
        if occ_fac_id == facility_id:
            raise TimetableError(f"Facility clash with dated {exc.exception_type} on {eff_d}.")
        if exc.student_group_id == student_group_id:
            raise TimetableError(f"Student group clash with dated {exc.exception_type} on {eff_d}.")
        exc_fac_ids = {exc.faculty_user_id} if exc.faculty_user_id else (_entry_faculty_ids(parent) if parent else set())
        if faculty_ids & exc_fac_ids:
            raise TimetableError(f"Faculty clash with dated {exc.exception_type} on {eff_d}.")

    # 3. Check against confirmed Allocations falling on this weekday within [effective_start_date, effective_end_date]
    confirmed = Allocation.query.filter(
        Allocation.facility_id == facility_id,
        Allocation.status == "Confirmed",
        Allocation.event_date >= effective_start_date,
        Allocation.event_date <= effective_end_date,
    ).all()
    for alloc in confirmed:
        if alloc.event_date.weekday() == day_of_week and _times_overlap(
            start_time, end_time, alloc.start_time, alloc.end_time
        ):
            raise TimetableError(
                f"Facility clash with confirmed booking {alloc.request.reference_code} on {alloc.event_date}."
            )


def create_timetable_entry(
    *,
    academic_term_id: int,
    program_id: int,
    student_group_id: int,
    subject_id: int,
    facility_id: int,
    day_of_week: int,
    start_time: time,
    end_time: time,
    effective_start_date: date,
    effective_end_date: date,
    faculty_user_ids: list[int],
    equipment_reqs: list[tuple[int, int]] | None = None,
    session_kind: str = "Lecture",
    notes: str | None = None,
    actor_id: int | None = None,
) -> TimetableEntry:
    term = db.session.get(AcademicTerm, academic_term_id)
    program = db.session.get(Program, program_id)
    group = db.session.get(StudentGroup, student_group_id)
    subject = db.session.get(Subject, subject_id)
    facility = _apply_row_lock(Facility.query.filter_by(id=facility_id)).first()

    if not all([term, program, group, subject, facility]):
        raise TimetableError("Term, program, student group, subject, and facility must all exist.")
    if group.program_id != program.id:
        raise TimetableError("Student group does not belong to the selected program.")
    if subject.program_id != program.id:
        raise TimetableError("Subject does not belong to the selected program.")
    if end_time <= start_time:
        raise TimetableError("End time must be after start time.")
    if effective_end_date < effective_start_date:
        raise TimetableError("Effective end date cannot precede start date.")
    if effective_start_date < term.start_date or effective_end_date > term.end_date:
        raise TimetableError(
            f"Effective dates must lie within term '{term.term_code}' ({term.start_date} to {term.end_date})."
        )
    if not faculty_user_ids:
        raise TimetableError("At least one faculty member must be assigned.")

    _check_working_day(day_of_week, start_time, end_time)
    _check_facility_for_timetable(facility, group, equipment_reqs)
    fac_set = set(faculty_user_ids)
    _check_clashes_for_recurring(
        exclude_entry_id=None,
        day_of_week=day_of_week,
        start_time=start_time,
        end_time=end_time,
        effective_start_date=effective_start_date,
        effective_end_date=effective_end_date,
        facility_id=facility.id,
        student_group_id=group.id,
        faculty_ids=fac_set,
    )

    entry = TimetableEntry(
        academic_term_id=term.id,
        program_id=program.id,
        student_group_id=group.id,
        subject_id=subject.id,
        facility_id=facility.id,
        day_of_week=day_of_week,
        start_time=start_time,
        end_time=end_time,
        effective_start_date=effective_start_date,
        effective_end_date=effective_end_date,
        session_kind=session_kind,
        notes=(notes or "").strip() or None,
        version=1,
        is_active=True,
        created_by_id=actor_id,
    )
    db.session.add(entry)
    db.session.flush()

    for fid in sorted(fac_set):
        db.session.add(TimetableEntryFaculty(timetable_entry_id=entry.id, faculty_user_id=fid))
    for eq_id, qty in equipment_reqs or []:
        db.session.add(TimetableEntryEquipment(timetable_entry_id=entry.id, equipment_id=eq_id, quantity=qty))

    db.session.add(
        TimetableChangeHistory(
            timetable_entry_id=entry.id,
            actor_id=actor_id,
            action="Created",
            summary=f"Created recurring {subject.subject_code} in {facility.facility_code} for {group.group_code}.",
        )
    )
    db.session.commit()
    return entry


def update_timetable_entry(
    entry: TimetableEntry,
    *,
    expected_version: int,
    facility_id: int,
    day_of_week: int,
    start_time: time,
    end_time: time,
    effective_start_date: date,
    effective_end_date: date,
    faculty_user_ids: list[int],
    equipment_reqs: list[tuple[int, int]] | None = None,
    session_kind: str = "Lecture",
    notes: str | None = None,
    actor_id: int | None = None,
) -> TimetableEntry:
    if entry.version != expected_version:
        raise TimetableError("This timetable entry was modified by another user. Reload and try again.")
    term = entry.academic_term
    group = entry.student_group
    facility = _apply_row_lock(Facility.query.filter_by(id=facility_id)).first()
    if not facility:
        raise TimetableError("Selected facility does not exist.")
    if end_time <= start_time:
        raise TimetableError("End time must be after start time.")
    if effective_end_date < effective_start_date:
        raise TimetableError("Effective end date cannot precede start date.")
    if effective_start_date < term.start_date or effective_end_date > term.end_date:
        raise TimetableError("Effective dates must lie within the academic term.")
    if not faculty_user_ids:
        raise TimetableError("At least one faculty member must be assigned.")

    _check_working_day(day_of_week, start_time, end_time)
    _check_facility_for_timetable(facility, group, equipment_reqs)
    fac_set = set(faculty_user_ids)
    _check_clashes_for_recurring(
        exclude_entry_id=entry.id,
        day_of_week=day_of_week,
        start_time=start_time,
        end_time=end_time,
        effective_start_date=effective_start_date,
        effective_end_date=effective_end_date,
        facility_id=facility.id,
        student_group_id=group.id,
        faculty_ids=fac_set,
    )

    entry.facility_id = facility.id
    entry.day_of_week = day_of_week
    entry.start_time = start_time
    entry.end_time = end_time
    entry.effective_start_date = effective_start_date
    entry.effective_end_date = effective_end_date
    entry.session_kind = session_kind
    entry.notes = (notes or "").strip() or None
    entry.version += 1

    TimetableEntryFaculty.query.filter_by(timetable_entry_id=entry.id).delete()
    for fid in sorted(fac_set):
        db.session.add(TimetableEntryFaculty(timetable_entry_id=entry.id, faculty_user_id=fid))

    TimetableEntryEquipment.query.filter_by(timetable_entry_id=entry.id).delete()
    for eq_id, qty in equipment_reqs or []:
        db.session.add(TimetableEntryEquipment(timetable_entry_id=entry.id, equipment_id=eq_id, quantity=qty))

    db.session.add(
        TimetableChangeHistory(
            timetable_entry_id=entry.id,
            actor_id=actor_id,
            action="Updated",
            summary=f"Updated entry #{entry.id} -> {facility.facility_code} {start_time.strftime('%H:%M')}–{end_time.strftime('%H:%M')}.",
        )
    )
    db.session.commit()
    return entry


def deactivate_timetable_entry(entry: TimetableEntry, *, actor_id: int | None = None) -> TimetableEntry:
    entry.is_active = False
    entry.version += 1
    db.session.add(
        TimetableChangeHistory(
            timetable_entry_id=entry.id,
            actor_id=actor_id,
            action="Deactivated",
            summary=f"Deactivated recurring timetable entry #{entry.id} ({entry.subject.subject_code}).",
        )
    )
    db.session.commit()
    return entry


def create_timetable_exception(
    *,
    exception_type: str,
    academic_term_id: int,
    student_group_id: int,
    subject_id: int,
    exception_date: date,
    reason: str,
    timetable_entry_id: int | None = None,
    replacement_date: date | None = None,
    facility_id: int | None = None,
    start_time: time | None = None,
    end_time: time | None = None,
    faculty_user_id: int | None = None,
    actor_id: int | None = None,
) -> TimetableException:
    if exception_type not in ("Cancelled", "Replacement", "Additional"):
        raise TimetableError("Invalid exception type.")
    term = db.session.get(AcademicTerm, academic_term_id)
    group = db.session.get(StudentGroup, student_group_id)
    subject = db.session.get(Subject, subject_id)
    if not term or not group or not subject:
        raise TimetableError("Academic term, student group, and subject must exist.")
    if not reason.strip():
        raise TimetableError("A reason is required for timetable exceptions.")

    parent = db.session.get(TimetableEntry, timetable_entry_id) if timetable_entry_id else None
    if exception_type in ("Cancelled", "Replacement") and not parent:
        raise TimetableError(f"{exception_type} exception must reference an existing timetable entry.")
    if parent:
        if exception_date < parent.effective_start_date or exception_date > parent.effective_end_date:
            raise TimetableError("Exception date must fall within the parent entry's effective dates.")
        if exception_date.weekday() != parent.day_of_week:
            raise TimetableError("Exception date must match the parent entry's day of week.")

    target_date = replacement_date if (exception_type == "Replacement" and replacement_date) else exception_date
    if target_date < term.start_date or target_date > term.end_date:
        raise TimetableError("Target exception date must lie within the academic term.")

    if exception_type in ("Replacement", "Additional"):
        eff_fac_id = facility_id or (parent.facility_id if parent else None)
        eff_start = start_time or (parent.start_time if parent else None)
        eff_end = end_time or (parent.end_time if parent else None)
        if not eff_fac_id or not eff_start or not eff_end:
            raise TimetableError("Facility, start time, and end time are required.")
        if eff_end <= eff_start:
            raise TimetableError("End time must be after start time.")
        _check_working_day(target_date.weekday(), eff_start, eff_end)
        facility = _apply_row_lock(Facility.query.filter_by(id=eff_fac_id)).first()
        _check_facility_for_timetable(facility, group)

        eff_faculty_ids = (
            {faculty_user_id}
            if faculty_user_id
            else (_entry_faculty_ids(parent) if parent else set())
        )

        # Check clashes on target_date
        day_occurrences = get_occurrences_for_date(target_date)
        for occ in day_occurrences:
            # Skip parent itself if replacement is on same exception_date
            if parent and occ["entry_id"] == parent.id and target_date == exception_date:
                continue
            if not _times_overlap(eff_start, eff_end, occ["start_time"], occ["end_time"]):
                continue
            if occ["facility_id"] == eff_fac_id:
                raise TimetableError(
                    f"Facility clash on {target_date} with {occ['subject'].subject_code}."
                )
            if occ["student_group_id"] == group.id:
                raise TimetableError(
                    f"Student group clash on {target_date} with {occ['subject'].subject_code}."
                )
            if eff_faculty_ids & occ["faculty_ids"]:
                raise TimetableError(
                    f"Faculty clash on {target_date} with {occ['subject'].subject_code}."
                )

        # Check confirmed allocations on target_date
        confirmed = Allocation.query.filter(
            Allocation.facility_id == eff_fac_id,
            Allocation.status == "Confirmed",
            Allocation.event_date == target_date,
        ).all()
        for alloc in confirmed:
            if _times_overlap(eff_start, eff_end, alloc.start_time, alloc.end_time):
                raise TimetableError(
                    f"Facility clash on {target_date} with confirmed booking {alloc.request.reference_code}."
                )

    exc = TimetableException(
        timetable_entry_id=parent.id if parent else None,
        academic_term_id=term.id,
        student_group_id=group.id,
        subject_id=subject.id,
        exception_type=exception_type,
        exception_date=exception_date,
        replacement_date=replacement_date if exception_type == "Replacement" else None,
        facility_id=facility_id,
        start_time=start_time,
        end_time=end_time,
        faculty_user_id=faculty_user_id,
        reason=reason.strip(),
        is_active=True,
        created_by_id=actor_id,
    )
    db.session.add(exc)
    db.session.flush()
    db.session.add(
        TimetableChangeHistory(
            timetable_entry_id=parent.id if parent else None,
            exception_id=exc.id,
            actor_id=actor_id,
            action=f"Exception:{exception_type}",
            summary=f"{exception_type} on {target_date} for {subject.subject_code}: {reason.strip()}",
        )
    )
    db.session.commit()
    return exc


def build_weekly_grid(
    anchor_date: date,
    *,
    academic_term_id: int | None = None,
    program_id: int | None = None,
    student_group_id: int | None = None,
    faculty_user_id: int | None = None,
) -> dict:
    """Build Monday-Saturday weekly timetable structure (08:00-17:45 with 10:00-10:15 break)."""
    monday = anchor_date - timedelta(days=anchor_date.weekday())
    days = []
    for offset in range(6):
        day_date = monday + timedelta(days=offset)
        occurrences = get_occurrences_for_date(
            day_date,
            academic_term_id=academic_term_id,
            program_id=program_id,
            student_group_id=student_group_id,
            faculty_user_id=faculty_user_id,
        )
        # Compute CSS positioning percentages within 08:00 (480m) to 17:45 (1065m) = 585 minutes
        positioned = []
        for occ in occurrences:
            s_min = max(480, occ["start_time"].hour * 60 + occ["start_time"].minute)
            e_min = min(1065, occ["end_time"].hour * 60 + occ["end_time"].minute)
            top_pct = round(((s_min - 480) / 585.0) * 100.0, 2)
            height_pct = max(6.0, round(((e_min - s_min) / 585.0) * 100.0, 2))
            occ_copy = dict(occ)
            occ_copy["top_pct"] = top_pct
            occ_copy["height_pct"] = height_pct
            positioned.append(occ_copy)
        days.append(
            {
                "date": day_date,
                "day_name": day_date.strftime("%A"),
                "occurrences": positioned,
            }
        )

    # Break strip 10:00 (600m) to 10:15 (615m)
    break_top_pct = round(((600 - 480) / 585.0) * 100.0, 2)
    break_height_pct = round((15 / 585.0) * 100.0, 2)
    hours = [f"{h:02d}:00" for h in range(8, 18)]

    return {
        "week_start": monday,
        "week_end": monday + timedelta(days=5),
        "days": days,
        "hours": hours,
        "break_top_pct": break_top_pct,
        "break_height_pct": break_height_pct,
    }
