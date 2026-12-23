import json
import secrets
from datetime import date, datetime, time, timedelta

from app.extensions import db
from app.models import (
    Allocation,
    AllocationDecision,
    AllocationRequest,
    Department,
    Equipment,
    Facility,
    FacultyProfile,
    MaintenanceRecord,
    RequestEquipment,
    SearchLog,
    Subject,
    TimetableEntry,
    User,
)
from app.models.maintenance import OPEN_MAINTENANCE_STATUSES
from app.models.user import utcnow
from app.services.authorization import ROLE_ADMIN, ROLE_COORDINATOR, ROLE_FACULTY, ROLE_STUDENT, ROLE_VIEWER
from app.services.notifications import create_notification, notify_admins
from app.services.timetable import get_facility_timetable_occurrences

RANKING_WEIGHTS = {
    "equipment": 50,
    "capacity": 30,
    "building": 20,
}

RANKING_PROFILE_WEIGHTS = {
    "balanced": {"equipment": 50.0, "capacity": 30.0, "building": 20.0, "accessibility": 0.0},
    "capacity_fit": {"equipment": 25.0, "capacity": 60.0, "building": 15.0, "accessibility": 0.0},
    "building_first": {"equipment": 25.0, "capacity": 20.0, "building": 55.0, "accessibility": 0.0},
    "equipment_first": {"equipment": 70.0, "capacity": 20.0, "building": 10.0, "accessibility": 0.0},
    "accessibility_first": {"equipment": 35.0, "capacity": 25.0, "building": 15.0, "accessibility": 25.0},
}

RANKING_PROFILE_LABELS = {
    "balanced": "Balanced (50% Equipment / 30% Capacity / 20% Building)",
    "capacity_fit": "Best Capacity Fit (60% Capacity / 25% Equipment / 15% Building)",
    "building_first": "Preferred Building First (55% Building / 25% Equipment / 20% Capacity)",
    "equipment_first": "Best Equipped First (70% Equipment / 20% Capacity / 10% Building)",
    "accessibility_first": "Accessibility Priority (35% Equip / 25% Cap / 25% Access / 15% Bldg)",
    "custom": "Custom Normalized Weights",
}


class AllocationError(ValueError):
    """Domain validation error for resource allocation."""


class ConfirmationBlockedError(AllocationError):
    """Raised when confirmation is blocked by a live clash or maintenance issue."""


def _apply_row_lock(query):
    if db.engine.dialect.name == "mysql":
        return query.with_for_update()
    return query


def _times_overlap(s1: time, e1: time, s2: time, e2: time) -> bool:
    return s1 < e2 and e1 > s2


def generate_reference_code(event_date: date | None = None) -> str:
    stamp = (event_date or utcnow().date()).strftime("%Y%m%d")
    for _ in range(10):
        suffix = secrets.token_hex(3).upper()
        code = f"CIARS-{stamp}-{suffix}"
        if not AllocationRequest.query.filter_by(reference_code=code).first():
            return code
    return f"CIARS-{stamp}-{secrets.token_hex(4).upper()}"


def resolve_ranking_weights(
    ranking_profile: str = "balanced",
    custom_weights: dict[str, float] | None = None,
) -> dict[str, float]:
    profile = (ranking_profile or "balanced").strip().lower()
    if profile == "custom" and custom_weights:
        raw = {
            "equipment": max(0.0, float(custom_weights.get("equipment", 50.0))),
            "capacity": max(0.0, float(custom_weights.get("capacity", 30.0))),
            "building": max(0.0, float(custom_weights.get("building", 20.0))),
            "accessibility": max(0.0, float(custom_weights.get("accessibility", 0.0))),
        }
        total = sum(raw.values())
        if total <= 0:
            return dict(RANKING_PROFILE_WEIGHTS["balanced"])
        return {k: round((v / total) * 100.0, 2) for k, v in raw.items()}
    return dict(RANKING_PROFILE_WEIGHTS.get(profile, RANKING_PROFILE_WEIGHTS["balanced"]))


def _normalize_equipment_reqs(
    equipment_reqs: list[tuple[int, int]] | dict[int, int] | None,
) -> list[tuple[int, int]]:
    if not equipment_reqs:
        return []
    if isinstance(equipment_reqs, dict):
        return [(int(k), int(v)) for k, v in equipment_reqs.items() if int(v) > 0]
    return [(int(eq_id), int(qty)) for eq_id, qty in equipment_reqs if int(qty) > 0]


def _pending_request_counts_by_facility(
    event_date: date,
    start_time: time,
    end_time: time,
    exclude_request_id: int | None = None,
) -> dict[int, int]:
    pending_reqs = AllocationRequest.query.filter(
        AllocationRequest.event_date == event_date,
        AllocationRequest.status.in_(("Pending", "Approved")),
        AllocationRequest.start_time < end_time,
        AllocationRequest.end_time > start_time,
    ).all()
    counts: dict[int, int] = {}
    for req in pending_reqs:
        if exclude_request_id and req.id == exclude_request_id:
            continue
        fid = req.target_facility_id
        if fid:
            counts[fid] = counts.get(fid, 0) + 1
    return counts


def facility_eligibility(
    *,
    event_date: date,
    start_time: time,
    end_time: time,
    expected_attendees: int,
    facility_type: str | None = None,
    department_id: int | None = None,
    equipment_reqs: list[tuple[int, int]] | dict[int, int] | None = None,
    require_accessible: bool = False,
    exclude_request_id: int | None = None,
    facility_ids: list[int] | None = None,
) -> tuple[list[Facility], list[dict]]:
    """Filter facilities against hard constraints; return (eligible, excluded_with_reasons)."""
    if end_time <= start_time:
        raise AllocationError("End time must be after start time.")
    if expected_attendees <= 0:
        raise AllocationError("Expected attendees must be greater than zero.")

    reqs = _normalize_equipment_reqs(equipment_reqs)
    q = Facility.query.order_by(Facility.facility_name.asc())
    if facility_ids is not None:
        q = q.filter(Facility.id.in_(facility_ids))
    candidates = q.all()

    eligible: list[Facility] = []
    excluded: list[dict] = []

    for fac in candidates:
        reasons: list[str] = []

        if not fac.is_active:
            reasons.append("Facility is inactive")
        if not fac.department or not fac.department.is_active:
            reasons.append("Department is inactive")
        if fac.operational_status != "Operational":
            reasons.append(f"Status is {fac.operational_status}")

        open_maint = fac.maintenance_records.filter(
            MaintenanceRecord.status.in_(OPEN_MAINTENANCE_STATUSES)
        ).count()
        if open_maint > 0:
            reasons.append(f"{open_maint} open maintenance ticket(s)")

        if facility_type and fac.facility_type != facility_type:
            reasons.append(f"Type is {fac.facility_type} (requested {facility_type})")

        if department_id and fac.department_id != department_id:
            reasons.append("Belongs to a different department")

        if fac.capacity < expected_attendees:
            reasons.append(f"Capacity {fac.capacity} is below {expected_attendees} attendees")

        if require_accessible and not fac.is_accessible:
            reasons.append("Room is not marked accessible")

        if reqs:
            assigned_map = {fe.equipment_id: fe for fe in fac.equipment_assignments}
            for eq_id, needed_qty in reqs:
                eq = db.session.get(Equipment, eq_id)
                eq_label = eq.equipment_name if eq else f"Equipment #{eq_id}"
                if not eq or not eq.is_active:
                    reasons.append(f"Requested equipment '{eq_label}' is inactive")
                    continue
                if eq.condition_status not in ("Good", "Fair"):
                    reasons.append(f"Equipment '{eq_label}' condition is '{eq.condition_status}'")
                fe = assigned_map.get(eq_id)
                have_qty = fe.quantity if fe else 0
                if have_qty < needed_qty:
                    reasons.append(f"Needs {needed_qty}x {eq_label} (has {have_qty})")

        # Confirmed allocation overlaps
        alloc_q = Allocation.query.filter(
            Allocation.facility_id == fac.id,
            Allocation.event_date == event_date,
            Allocation.status == "Confirmed",
            Allocation.start_time < end_time,
            Allocation.end_time > start_time,
        )
        if exclude_request_id:
            alloc_q = alloc_q.filter(Allocation.request_id != exclude_request_id)
        overlapping_allocs = alloc_q.all()
        if overlapping_allocs:
            refs = ", ".join(a.request.reference_code for a in overlapping_allocs if a.request)
            reasons.append(f"Confirmed booking overlap ({refs})")

        # Live timetable occurrence overlaps
        tt_occurrences = get_facility_timetable_occurrences(fac.id, event_date)
        for occ in tt_occurrences:
            if _times_overlap(start_time, end_time, occ["start_time"], occ["end_time"]):
                subj_code = occ["subject"].subject_code if occ.get("subject") else "Class"
                reasons.append(
                    f"Timetable clash with {subj_code} "
                    f"({occ['start_time'].strftime('%H:%M')}–{occ['end_time'].strftime('%H:%M')})"
                )
                break

        if reasons:
            excluded.append({"facility": fac, "reasons": reasons})
        else:
            eligible.append(fac)

    return eligible, excluded


def score_facility(
    facility: Facility,
    *,
    expected_attendees: int,
    preferred_building: str | None = None,
    equipment_reqs: list[tuple[int, int]] | dict[int, int] | None = None,
    ranking_profile: str = "balanced",
    custom_weights: dict[str, float] | None = None,
    extended_signals: bool = False,
    reference_date: date | None = None,
) -> dict:
    """Compute weighted 0-100 relevance score with explainable breakdown."""
    weights = resolve_ranking_weights(ranking_profile, custom_weights)
    w_eq = weights["equipment"]
    w_cap = weights["capacity"]
    w_bldg = weights["building"]
    w_acc = weights.get("accessibility", 0.0)

    reqs = _normalize_equipment_reqs(equipment_reqs)
    explanation: list[str] = []

    # 1. Equipment match
    assigned_map = {fe.equipment_id: fe for fe in facility.equipment_assignments}
    if not reqs:
        eq_score = w_eq
        explanation.append(f"Equipment: {eq_score:.1f}/{w_eq:.0f} (no specialized equipment required)")
    else:
        matched_ratio_sum = 0.0
        for eq_id, needed in reqs:
            fe = assigned_map.get(eq_id)
            have = fe.quantity if fe else 0
            matched_ratio_sum += min(1.0, have / max(1, needed))
        avg_ratio = matched_ratio_sum / len(reqs)
        eq_score = round(w_eq * avg_ratio, 2)
        if avg_ratio >= 1.0:
            explanation.append(f"Equipment: {eq_score:.1f}/{w_eq:.0f} (all {len(reqs)} requirement(s) met)")
        else:
            explanation.append(f"Equipment: {eq_score:.1f}/{w_eq:.0f} (partial match {avg_ratio * 100:.0f}%)")

    # 2. Capacity fit (full marks when capacity <= 1.25 * expected_attendees)
    ideal_ceiling = expected_attendees * 1.25
    if facility.capacity <= ideal_ceiling:
        cap_ratio = 1.0 if facility.capacity >= expected_attendees else (facility.capacity / max(1, expected_attendees))
        cap_note = "ideal fit (within 1.25x attendees)"
    else:
        cap_ratio = min(1.0, ideal_ceiling / facility.capacity)
        cap_note = f"oversized ({facility.capacity} seats vs {expected_attendees} attendees)"
    cap_score = round(w_cap * cap_ratio, 2)
    explanation.append(f"Capacity: {cap_score:.1f}/{w_cap:.0f} ({cap_note})")

    # 3. Building preference
    pref_clean = (preferred_building or "").strip().lower()
    if not pref_clean or facility.building_name.strip().lower() == pref_clean:
        bldg_score = w_bldg
        bldg_note = "matches preferred building" if pref_clean else "no building preference"
    else:
        bldg_score = 0.0
        bldg_note = f"in {facility.building_name} (preferred {preferred_building})"
    explanation.append(f"Building: {bldg_score:.1f}/{w_bldg:.0f} ({bldg_note})")

    # 4. Accessibility component (if profile weights accessibility)
    acc_score = 0.0
    if w_acc > 0:
        if facility.is_accessible and facility.floor_number == 0:
            acc_score = w_acc
            acc_note = "ground-floor accessible"
        elif facility.is_accessible:
            acc_score = round(w_acc * 0.85, 2)
            acc_note = f"accessible (floor {facility.floor_number})"
        else:
            acc_score = 0.0
            acc_note = "not marked accessible"
        explanation.append(f"Accessibility: {acc_score:.1f}/{w_acc:.0f} ({acc_note})")

    base_total = eq_score + cap_score + bldg_score + acc_score

    signals = {
        "equipment_condition_bonus": 0.0,
        "load_balance_bonus": 0.0,
        "accessibility_bonus": 0.0,
        "maintenance_recency_penalty": 0.0,
    }
    signal_adjustment = 0.0
    if extended_signals:
        # Equipment condition & surplus (+0 to +2.5)
        if reqs:
            good_count = 0
            has_spare = False
            for eq_id, needed in reqs:
                eq = db.session.get(Equipment, eq_id)
                fe = assigned_map.get(eq_id)
                if eq and eq.condition_status == "Good":
                    good_count += 1
                if fe and fe.quantity > needed:
                    has_spare = True
            cond_bonus = (good_count / len(reqs)) * 1.5 + (1.0 if has_spare else 0.0)
            signals["equipment_condition_bonus"] = round(cond_bonus, 2)
        else:
            signals["equipment_condition_bonus"] = 1.0

        # Utilization / load-balancing (+0 to +2.0 for lower 7-day booking count)
        ref_d = reference_date or utcnow().date()
        recent_bookings = Allocation.query.filter(
            Allocation.facility_id == facility.id,
            Allocation.status == "Confirmed",
            Allocation.event_date >= ref_d - timedelta(days=3),
            Allocation.event_date <= ref_d + timedelta(days=3),
        ).count()
        load_bonus = max(0.0, 2.0 - 0.5 * recent_bookings)
        signals["load_balance_bonus"] = round(load_bonus, 2)

        # Accessibility / ground-floor bonus (+0 to +1.5 when not already weighted)
        if w_acc == 0 and facility.is_accessible:
            signals["accessibility_bonus"] = 1.5 if facility.floor_number == 0 else 0.8

        # Maintenance recency penalty (-0 to -3.0 for resolved tickets in last 30 days)
        cutoff = utcnow() - timedelta(days=30)
        recent_maint = facility.maintenance_records.filter(
            MaintenanceRecord.resolved_at.isnot(None),
            MaintenanceRecord.resolved_at >= cutoff,
        ).count()
        if recent_maint:
            signals["maintenance_recency_penalty"] = round(-min(3.0, recent_maint * 1.5), 2)

        signal_adjustment = (
            signals["equipment_condition_bonus"]
            + signals["load_balance_bonus"]
            + signals["accessibility_bonus"]
            + signals["maintenance_recency_penalty"]
        )
        explanation.append(
            f"Multi-factor signals: {signal_adjustment:+.2f} "
            f"(equip cond {signals['equipment_condition_bonus']:+.1f}, "
            f"load balance {signals['load_balance_bonus']:+.1f}, "
            f"access {signals['accessibility_bonus']:+.1f}, "
            f"maint {signals['maintenance_recency_penalty']:+.1f})"
        )

    total_score = round(max(0.0, min(100.0, base_total + signal_adjustment)), 2)

    breakdown = {
        "equipment": round(eq_score, 2),
        "capacity": round(cap_score, 2),
        "building": round(bldg_score, 2),
        "accessibility": round(acc_score, 2),
        "weights": weights,
        "signals": signals,
        "signal_adjustment": round(signal_adjustment, 2),
    }

    return {
        "facility": facility,
        "score": total_score,
        "breakdown": breakdown,
        "explanation": explanation,
        "signals": signals,
    }


def _find_near_miss_suggestions(
    *,
    event_date: date,
    start_time: time,
    end_time: time,
    expected_attendees: int,
    facility_type: str | None = None,
    department_id: int | None = None,
    preferred_building: str | None = None,
    equipment_reqs: list[tuple[int, int]] | dict[int, int] | None = None,
    require_accessible: bool = False,
    ranking_profile: str = "balanced",
    custom_weights: dict[str, float] | None = None,
    exclude_request_id: int | None = None,
) -> list[dict]:
    """Fallback search when 0 exact matches exist: time shifts and relaxed constraints."""
    suggestions: list[dict] = []
    seen_keys: set[tuple] = set()
    duration_minutes = (end_time.hour * 60 + end_time.minute) - (start_time.hour * 60 + start_time.minute)
    if duration_minutes <= 0:
        return []

    # 1. Time-shift suggestions on the same date
    for shift_min in (-30, 30, -60, 60, -90, 90, -120, 120):
        start_total = start_time.hour * 60 + start_time.minute + shift_min
        end_total = start_total + duration_minutes
        if start_total < 7 * 60 or end_total > 21 * 60:
            continue
        s_t = time(start_total // 60, start_total % 60)
        e_t = time(end_total // 60, end_total % 60)
        elig, _ = facility_eligibility(
            event_date=event_date,
            start_time=s_t,
            end_time=e_t,
            expected_attendees=expected_attendees,
            facility_type=facility_type,
            department_id=department_id,
            equipment_reqs=equipment_reqs,
            require_accessible=require_accessible,
            exclude_request_id=exclude_request_id,
        )
        for fac in elig:
            key = ("time", fac.id, s_t, e_t)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            scored = score_facility(
                fac,
                expected_attendees=expected_attendees,
                preferred_building=preferred_building,
                equipment_reqs=equipment_reqs,
                ranking_profile=ranking_profile,
                custom_weights=custom_weights,
                reference_date=event_date,
            )
            direction = "later" if shift_min > 0 else "earlier"
            penalty = min(20.0, abs(shift_min) / 10.0)
            adj_score = round(max(0.0, scored["score"] - penalty), 2)
            scored["score"] = adj_score
            scored["relaxation_badge"] = f"Starts {abs(shift_min)} min {direction} ({s_t.strftime('%H:%M')}–{e_t.strftime('%H:%M')})"
            scored["suggested_start_time"] = s_t
            scored["suggested_end_time"] = e_t
            suggestions.append(scored)

    # 2. Relaxed facility_type / department / building (same time slot)
    if facility_type or department_id or require_accessible:
        elig_relaxed, _ = facility_eligibility(
            event_date=event_date,
            start_time=start_time,
            end_time=end_time,
            expected_attendees=expected_attendees,
            facility_type=None,
            department_id=None,
            equipment_reqs=equipment_reqs,
            require_accessible=False,
            exclude_request_id=exclude_request_id,
        )
        for fac in elig_relaxed:
            key = ("relaxed", fac.id, start_time, end_time)
            if key in seen_keys:
                continue
            seen_keys.add(key)
            relaxed_bits = []
            if facility_type and fac.facility_type != facility_type:
                relaxed_bits.append(f"type: {fac.facility_type}")
            if department_id and fac.department_id != department_id:
                relaxed_bits.append(f"dept: {fac.department.code}")
            if require_accessible and not fac.is_accessible:
                relaxed_bits.append("accessibility")
            if not relaxed_bits:
                continue
            scored = score_facility(
                fac,
                expected_attendees=expected_attendees,
                preferred_building=preferred_building,
                equipment_reqs=equipment_reqs,
                ranking_profile=ranking_profile,
                custom_weights=custom_weights,
                reference_date=event_date,
            )
            scored["score"] = round(max(0.0, scored["score"] - 10.0 * len(relaxed_bits)), 2)
            scored["relaxation_badge"] = "Relaxed " + ", ".join(relaxed_bits)
            scored["suggested_start_time"] = start_time
            scored["suggested_end_time"] = end_time
            suggestions.append(scored)

    suggestions.sort(key=lambda item: (-item["score"], item["facility"].facility_name.lower()))
    return suggestions[:8]


def search_and_rank_facilities(
    *,
    event_date: date,
    start_time: time,
    end_time: time,
    expected_attendees: int,
    facility_type: str | None = None,
    department_id: int | None = None,
    preferred_building: str | None = None,
    equipment_reqs: list[tuple[int, int]] | dict[int, int] | None = None,
    require_accessible: bool = False,
    ranking_profile: str = "balanced",
    custom_weights: dict[str, float] | None = None,
    extended_signals: bool = False,
    sort_by: str = "score",
    exclude_request_id: int | None = None,
    exclude_facility_id: int | None = None,
    include_fallback: bool = True,
) -> dict:
    """Full Theme 2 search, eligibility filtering, and weighted ranking pipeline."""
    eligible, excluded = facility_eligibility(
        event_date=event_date,
        start_time=start_time,
        end_time=end_time,
        expected_attendees=expected_attendees,
        facility_type=facility_type,
        department_id=department_id,
        equipment_reqs=equipment_reqs,
        require_accessible=require_accessible,
        exclude_request_id=exclude_request_id,
    )

    pending_counts = _pending_request_counts_by_facility(
        event_date, start_time, end_time, exclude_request_id=exclude_request_id
    )

    ranked = []
    for fac in eligible:
        if exclude_facility_id and fac.id == exclude_facility_id:
            continue
        item = score_facility(
            fac,
            expected_attendees=expected_attendees,
            preferred_building=preferred_building,
            equipment_reqs=equipment_reqs,
            ranking_profile=ranking_profile,
            custom_weights=custom_weights,
            extended_signals=extended_signals,
            reference_date=event_date,
        )
        item["pending_request_count"] = pending_counts.get(fac.id, 0)
        ranked.append(item)

    if sort_by == "capacity_asc":
        ranked.sort(key=lambda x: (x["facility"].capacity, -x["score"], x["facility"].facility_name.lower()))
    elif sort_by == "name":
        ranked.sort(key=lambda x: x["facility"].facility_name.lower())
    else:
        ranked.sort(key=lambda x: (-x["score"], x["facility"].facility_name.lower()))

    for idx, item in enumerate(ranked, start=1):
        item["rank"] = idx

    fallback = []
    if include_fallback and not ranked:
        fallback = _find_near_miss_suggestions(
            event_date=event_date,
            start_time=start_time,
            end_time=end_time,
            expected_attendees=expected_attendees,
            facility_type=facility_type,
            department_id=department_id,
            preferred_building=preferred_building,
            equipment_reqs=equipment_reqs,
            require_accessible=require_accessible,
            ranking_profile=ranking_profile,
            custom_weights=custom_weights,
            exclude_request_id=exclude_request_id,
        )

    return {
        "ranked": ranked,
        "excluded": excluded,
        "fallback": fallback,
        "weights": resolve_ranking_weights(ranking_profile, custom_weights),
        "ranking_profile": ranking_profile,
    }


def recommend_alternatives(
    allocation_request: AllocationRequest,
    *,
    ranking_profile: str | None = None,
    extended_signals: bool = False,
) -> dict:
    """Search and rank in-scope alternative facilities for an AllocationRequest."""
    eq_reqs = [(re.equipment_id, re.quantity) for re in allocation_request.equipment_requirements]
    profile = ranking_profile or allocation_request.ranking_profile or "balanced"
    result = search_and_rank_facilities(
        event_date=allocation_request.event_date,
        start_time=allocation_request.start_time,
        end_time=allocation_request.end_time,
        expected_attendees=allocation_request.expected_attendees,
        facility_type=allocation_request.facility_type,
        department_id=allocation_request.department_id,
        preferred_building=allocation_request.preferred_building,
        equipment_reqs=eq_reqs,
        require_accessible=allocation_request.require_accessible,
        ranking_profile=profile,
        extended_signals=extended_signals,
        exclude_request_id=allocation_request.id,
        exclude_facility_id=allocation_request.requested_facility_id,
        include_fallback=True,
    )
    return result


def log_search_event(
    *,
    user_id: int | None,
    search_type: str,
    query_summary: str,
    ranking_profile: str,
    weights: dict,
    eligible_count: int,
    excluded_count: int,
    fallback_count: int,
    top_facility_id: int | None = None,
) -> SearchLog:
    entry = SearchLog(
        user_id=user_id,
        search_type=search_type,
        query_summary=query_summary[:255],
        ranking_profile=ranking_profile,
        weights_json=json.dumps(weights),
        eligible_count=eligible_count,
        excluded_count=excluded_count,
        fallback_count=fallback_count,
        top_facility_id=top_facility_id,
    )
    db.session.add(entry)
    db.session.commit()
    return entry


def record_search_selection(
    search_log_id: int | None,
    *,
    selected_facility_id: int,
    selected_rank: int | None = None,
) -> None:
    if not search_log_id:
        return
    entry = db.session.get(SearchLog, search_log_id)
    if entry:
        entry.selected_facility_id = selected_facility_id
        entry.selected_rank = selected_rank
        db.session.commit()


def get_search_analytics() -> dict:
    """Compute Theme 2 quantitative Search & Ranking evaluation metrics."""
    logs = SearchLog.query.order_by(SearchLog.created_at.desc()).all()
    total = len(logs)
    zero_results = sum(1 for l in logs if l.eligible_count == 0)
    with_selection = [l for l in logs if l.selected_rank and l.selected_rank > 0]

    mrr = 0.0
    avg_rank = 0.0
    top1_hits = 0
    if with_selection:
        mrr = round(sum(1.0 / l.selected_rank for l in with_selection) / len(with_selection), 4)
        avg_rank = round(sum(l.selected_rank for l in with_selection) / len(with_selection), 2)
        top1_hits = sum(1 for l in with_selection if l.selected_rank == 1)

    profile_counts: dict[str, int] = {}
    for l in logs:
        profile_counts[l.ranking_profile] = profile_counts.get(l.ranking_profile, 0) + 1

    return {
        "total_searches": total,
        "zero_result_count": zero_results,
        "zero_result_rate": round((zero_results / total) * 100.0, 1) if total else 0.0,
        "selection_count": len(with_selection),
        "mrr": mrr,
        "avg_selection_rank": avg_rank,
        "top1_hit_rate": round((top1_hits / len(with_selection)) * 100.0, 1) if with_selection else 0.0,
        "profile_counts": profile_counts,
        "recent_logs": logs[:15],
    }


def _field_match_score(query: str, *fields: tuple[str | None, int]) -> float:
    q = query.strip().lower()
    if not q:
        return 0.0
    best = 0.0
    for text_val, weight in fields:
        if not text_val:
            continue
        t = text_val.strip().lower()
        if t == q:
            best = max(best, weight * 1.0)
        elif t.startswith(q):
            best = max(best, weight * 0.75)
        elif f" {q}" in t:
            best = max(best, weight * 0.55)
        elif q in t:
            best = max(best, weight * 0.35)
    return round(best, 2)


def global_search(query_text: str, user: User, limit: int = 30) -> list[dict]:
    """Role-scoped cross-entity keyword search ranked by weighted field relevance."""
    q = (query_text or "").strip()
    if not q:
        return []

    role_name = user.role_name
    results: list[dict] = []

    # 1. Facilities
    for fac in Facility.query.all():
        s = _field_match_score(
            q,
            (fac.facility_code, 100),
            (fac.facility_name, 90),
            (fac.building_name, 55),
            (fac.facility_type, 50),
        )
        if s > 0:
            results.append(
                {
                    "entity_type": "Facility",
                    "title": f"{fac.facility_code} — {fac.facility_name}",
                    "subtitle": f"{fac.facility_type} | {fac.building_name} | Cap: {fac.capacity} | {fac.operational_status}",
                    "score": s,
                    "endpoint": "infrastructure.facility_detail",
                    "params": {"facility_id": fac.id},
                }
            )

    # 2. Equipment
    for eq in Equipment.query.all():
        s = _field_match_score(
            q,
            (eq.equipment_code, 100),
            (eq.equipment_name, 90),
            (eq.category, 55),
            (eq.description, 35),
        )
        if s > 0:
            results.append(
                {
                    "entity_type": "Equipment",
                    "title": f"{eq.equipment_code} — {eq.equipment_name}",
                    "subtitle": f"{eq.category} | Qty: {eq.total_quantity} | {eq.condition_status}",
                    "score": s,
                    "endpoint": "infrastructure.equipment_detail",
                    "params": {"equipment_id": eq.id},
                }
            )

    # 3. Faculty
    for fp in FacultyProfile.query.all():
        u = fp.user
        s = _field_match_score(
            q,
            (fp.employee_code, 100),
            (u.full_name if u else None, 90),
            (fp.specialization, 60),
            (fp.designation, 45),
        )
        if s > 0:
            results.append(
                {
                    "entity_type": "Faculty",
                    "title": f"{u.full_name if u else fp.employee_code} ({fp.employee_code})",
                    "subtitle": f"{fp.designation} | {fp.department.code if fp.department else ''}",
                    "score": s,
                    "endpoint": "faculty.admin_list" if role_name == ROLE_ADMIN else "timetable.index",
                    "params": {"q": fp.employee_code} if role_name == ROLE_ADMIN else {},
                }
            )

    # 4. Subjects
    for subj in Subject.query.all():
        s = _field_match_score(
            q,
            (subj.subject_code, 100),
            (subj.subject_name, 90),
            (subj.session_type, 40),
        )
        if s > 0:
            results.append(
                {
                    "entity_type": "Subject",
                    "title": f"{subj.subject_code} — {subj.subject_name}",
                    "subtitle": f"Sem {subj.semester_number} | {subj.session_type} | {subj.credits} credits",
                    "score": s,
                    "endpoint": "academic.subjects" if role_name in (ROLE_ADMIN, ROLE_COORDINATOR) else "timetable.index",
                    "params": {},
                }
            )

    # 5. Allocation Requests (role-scoped!)
    if role_name != ROLE_STUDENT:
        req_q = AllocationRequest.query
        if role_name == ROLE_FACULTY:
            req_q = req_q.filter(AllocationRequest.requester_id == user.id)
        for req in req_q.all():
            s = _field_match_score(
                q,
                (req.reference_code, 100),
                (req.purpose, 85),
                (req.preferred_building, 45),
                (req.status, 35),
            )
            if s > 0:
                results.append(
                    {
                        "entity_type": "Allocation Request",
                        "title": f"{req.reference_code} — {req.purpose}",
                        "subtitle": f"{req.event_date} {req.start_time.strftime('%H:%M')}–{req.end_time.strftime('%H:%M')} | Status: {req.status}",
                        "score": s,
                        "endpoint": "allocations.request_detail",
                        "params": {"request_id": req.id},
                    }
                )

    # 6. Timetable Entries
    tt_q = TimetableEntry.query.filter_by(is_active=True)
    for entry in tt_q.all():
        subj_code = entry.subject.subject_code if entry.subject else ""
        subj_name = entry.subject.subject_name if entry.subject else ""
        fac_code = entry.facility.facility_code if entry.facility else ""
        s = _field_match_score(
            q,
            (subj_code, 95),
            (subj_name, 80),
            (fac_code, 70),
            (entry.notes, 35),
        )
        if s > 0:
            results.append(
                {
                    "entity_type": "Timetable Session",
                    "title": f"{subj_code} — {subj_name} ({fac_code})",
                    "subtitle": f"{entry.start_time.strftime('%H:%M')}–{entry.end_time.strftime('%H:%M')} | Group: {entry.student_group.group_code if entry.student_group else ''}",
                    "score": s,
                    "endpoint": "timetable.index",
                    "params": {},
                }
            )

    results.sort(key=lambda r: (-r["score"], r["title"].lower()))
    return results[:limit]


def create_allocation_request(
    *,
    requester: User,
    department_id: int,
    facility_type: str,
    purpose: str,
    event_date: date,
    start_time: time,
    end_time: time,
    expected_attendees: int,
    requested_facility_id: int | None = None,
    preferred_building: str | None = None,
    require_accessible: bool = False,
    ranking_profile: str = "balanced",
    request_kind: str = "Space",
    equipment_reqs: list[tuple[int, int]] | dict[int, int] | None = None,
    remarks: str | None = None,
    search_log_id: int | None = None,
    selected_rank: int | None = None,
) -> AllocationRequest:
    if end_time <= start_time:
        raise AllocationError("End time must be after start time.")
    if expected_attendees <= 0:
        raise AllocationError("Expected attendees must be greater than zero.")
    dept = db.session.get(Department, department_id)
    if not dept or not dept.is_active:
        raise AllocationError("Selected department must be active.")
    if requester.role_name == ROLE_FACULTY:
        if requester.department_id and requester.department_id != department_id:
            raise AllocationError("Faculty requests must be submitted under your assigned department.")
        if not requested_facility_id:
            raise AllocationError("Faculty requests require selecting a target facility.")

    req = AllocationRequest(
        reference_code=generate_reference_code(event_date),
        requester_id=requester.id,
        department_id=department_id,
        requested_facility_id=requested_facility_id,
        selected_facility_id=requested_facility_id,
        facility_type=facility_type,
        request_kind=request_kind,
        purpose=purpose.strip(),
        event_date=event_date,
        start_time=start_time,
        end_time=end_time,
        expected_attendees=expected_attendees,
        preferred_building=(preferred_building or "").strip() or None,
        require_accessible=bool(require_accessible),
        ranking_profile=ranking_profile or "balanced",
        remarks=(remarks or "").strip() or None,
        status="Pending",
    )
    db.session.add(req)
    db.session.flush()

    for eq_id, qty in _normalize_equipment_reqs(equipment_reqs):
        db.session.add(RequestEquipment(request_id=req.id, equipment_id=eq_id, quantity=qty))

    db.session.add(
        AllocationDecision(
            request_id=req.id,
            actor_id=requester.id,
            action="Requested",
            notes=f"Submitted request {req.reference_code} for {event_date} ({start_time.strftime('%H:%M')}–{end_time.strftime('%H:%M')}).",
        )
    )

    create_notification(
        requester.id,
        f"Request Submitted: {req.reference_code}",
        f"Your {req.request_kind.lower()} request '{req.purpose}' on {req.event_date} has been queued for review.",
        category="info",
        related_request_id=req.id,
    )
    notify_admins(
        f"New Allocation Request: {req.reference_code}",
        f"{requester.full_name} requested {req.facility_type} on {req.event_date} ({req.start_time.strftime('%H:%M')}–{req.end_time.strftime('%H:%M')}).",
        category="info",
        related_request_id=req.id,
        exclude_user_id=requester.id,
    )
    db.session.commit()

    if search_log_id and requested_facility_id:
        record_search_selection(
            search_log_id,
            selected_facility_id=requested_facility_id,
            selected_rank=selected_rank,
        )
    return req


def select_alternative(
    req: AllocationRequest,
    *,
    facility_id: int,
    actor: User,
    notes: str | None = None,
) -> AllocationRequest:
    if req.status not in ("Pending", "Approved"):
        raise AllocationError("Alternatives can only be selected for Pending or Approved requests.")
    fac = db.session.get(Facility, facility_id)
    if not fac:
        raise AllocationError("Selected alternative facility does not exist.")

    eq_reqs = [(re.equipment_id, re.quantity) for re in req.equipment_requirements]
    eligible, excluded = facility_eligibility(
        event_date=req.event_date,
        start_time=req.start_time,
        end_time=req.end_time,
        expected_attendees=req.expected_attendees,
        facility_type=req.facility_type,
        department_id=req.department_id,
        equipment_reqs=eq_reqs,
        require_accessible=req.require_accessible,
        exclude_request_id=req.id,
        facility_ids=[facility_id],
    )
    if not eligible:
        reason_txt = "; ".join(excluded[0]["reasons"]) if excluded else "Facility is not eligible."
        raise AllocationError(f"Selected facility '{fac.facility_code}' is not eligible: {reason_txt}")

    # Cancel any existing Approved (unconfirmed) proposal and return to Pending review
    for alloc in req.allocations:
        if alloc.status == "Approved":
            alloc.status = "Cancelled"
            alloc.cancelled_at = utcnow()
    req.status = "Pending"
    req.selected_facility_id = facility_id

    db.session.add(
        AllocationDecision(
            request_id=req.id,
            actor_id=actor.id,
            action="Alternative selected",
            notes=notes or f"Selected alternative facility {fac.facility_code} ({fac.facility_name}); returned to Pending review.",
        )
    )
    notify_admins(
        f"Alternative Selected: {req.reference_code}",
        f"{actor.full_name} selected {fac.facility_code} for {req.reference_code}. Ready for review.",
        category="info",
        related_request_id=req.id,
        exclude_user_id=actor.id,
    )
    db.session.commit()
    return req


def approve_request(
    req: AllocationRequest,
    *,
    actor: User,
    facility_id: int | None = None,
    notes: str | None = None,
) -> Allocation:
    locked_req = _apply_row_lock(AllocationRequest.query.filter_by(id=req.id)).first()
    if locked_req.status != "Pending":
        raise AllocationError("Only Pending requests can be approved.")
    target_fac_id = facility_id or locked_req.target_facility_id
    if not target_fac_id:
        raise AllocationError("A facility must be specified to approve this request.")

    fac = _apply_row_lock(Facility.query.filter_by(id=target_fac_id)).first()
    if not fac:
        raise AllocationError("Target facility does not exist.")

    eq_reqs = [(re.equipment_id, re.quantity) for re in locked_req.equipment_requirements]
    eligible, excluded = facility_eligibility(
        event_date=locked_req.event_date,
        start_time=locked_req.start_time,
        end_time=locked_req.end_time,
        expected_attendees=locked_req.expected_attendees,
        facility_type=locked_req.facility_type,
        department_id=locked_req.department_id,
        equipment_reqs=eq_reqs,
        require_accessible=locked_req.require_accessible,
        exclude_request_id=locked_req.id,
        facility_ids=[fac.id],
    )
    if not eligible:
        reason_txt = "; ".join(excluded[0]["reasons"]) if excluded else "Facility is ineligible."
        raise AllocationError(f"Cannot approve with {fac.facility_code}: {reason_txt}")

    locked_req.selected_facility_id = fac.id
    locked_req.status = "Approved"

    alloc = Allocation(
        request_id=locked_req.id,
        facility_id=fac.id,
        event_date=locked_req.event_date,
        start_time=locked_req.start_time,
        end_time=locked_req.end_time,
        status="Approved",
        approved_by_id=actor.id,
        approved_at=utcnow(),
    )
    db.session.add(alloc)
    db.session.flush()

    db.session.add(
        AllocationDecision(
            request_id=locked_req.id,
            allocation_id=alloc.id,
            actor_id=actor.id,
            action="Approved",
            notes=notes or f"Approved proposal for {fac.facility_code} (awaiting confirmation).",
        )
    )
    create_notification(
        locked_req.requester_id,
        f"Request Approved: {locked_req.reference_code}",
        f"Proposal approved for {fac.facility_code} on {locked_req.event_date}. Final confirmation pending.",
        category="success",
        related_request_id=locked_req.id,
        related_allocation_id=alloc.id,
    )
    db.session.commit()
    return alloc


def confirm_allocation(
    alloc: Allocation,
    *,
    actor: User,
    notes: str | None = None,
) -> Allocation:
    locked_alloc = _apply_row_lock(Allocation.query.filter_by(id=alloc.id)).first()
    locked_req = _apply_row_lock(AllocationRequest.query.filter_by(id=locked_alloc.request_id)).first()
    locked_fac = _apply_row_lock(Facility.query.filter_by(id=locked_alloc.facility_id)).first()

    if locked_alloc.status != "Approved":
        raise AllocationError("Only Approved proposals can be confirmed.")

    eq_reqs = [(re.equipment_id, re.quantity) for re in locked_req.equipment_requirements]
    eligible, excluded = facility_eligibility(
        event_date=locked_alloc.event_date,
        start_time=locked_alloc.start_time,
        end_time=locked_alloc.end_time,
        expected_attendees=locked_req.expected_attendees,
        facility_type=locked_req.facility_type,
        department_id=locked_req.department_id,
        equipment_reqs=eq_reqs,
        require_accessible=locked_req.require_accessible,
        exclude_request_id=locked_req.id,
        facility_ids=[locked_fac.id],
    )
    if not eligible:
        reason_txt = "; ".join(excluded[0]["reasons"]) if excluded else "Live eligibility check failed."
        db.session.add(
            AllocationDecision(
                request_id=locked_req.id,
                allocation_id=locked_alloc.id,
                actor_id=actor.id,
                action="Confirmation blocked",
                notes=f"Blocked for {locked_fac.facility_code}: {reason_txt}",
            )
        )
        create_notification(
            locked_req.requester_id,
            f"Confirmation Blocked: {locked_req.reference_code}",
            f"{locked_fac.facility_code} is no longer available ({reason_txt}). Please select an alternative room.",
            category="warning",
            related_request_id=locked_req.id,
            related_allocation_id=locked_alloc.id,
        )
        db.session.commit()
        raise ConfirmationBlockedError(
            f"Confirmation blocked for {locked_fac.facility_code}: {reason_txt}"
        )

    locked_alloc.status = "Confirmed"
    locked_alloc.confirmed_by_id = actor.id
    locked_alloc.confirmed_at = utcnow()
    locked_req.status = "Confirmed"

    db.session.add(
        AllocationDecision(
            request_id=locked_req.id,
            allocation_id=locked_alloc.id,
            actor_id=actor.id,
            action="Confirmed",
            notes=notes or f"Confirmed booking in {locked_fac.facility_code}.",
        )
    )
    create_notification(
        locked_req.requester_id,
        f"Booking Confirmed: {locked_req.reference_code}",
        f"Confirmed {locked_fac.facility_code} ({locked_fac.facility_name}) on {locked_alloc.event_date} "
        f"{locked_alloc.start_time.strftime('%H:%M')}–{locked_alloc.end_time.strftime('%H:%M')}.",
        category="success",
        related_request_id=locked_req.id,
        related_allocation_id=locked_alloc.id,
    )
    db.session.commit()
    return locked_alloc


def replace_alternative(
    req: AllocationRequest,
    *,
    new_facility_id: int,
    actor: User,
    notes: str | None = None,
) -> Allocation:
    if req.status not in ("Pending", "Approved"):
        raise AllocationError("Cannot replace facility on a Confirmed, Rejected, or Cancelled request.")
    for alloc in req.allocations:
        if alloc.status == "Approved":
            alloc.status = "Cancelled"
            alloc.cancelled_at = utcnow()
    req.status = "Pending"
    req.selected_facility_id = new_facility_id
    db.session.flush()
    new_alloc = approve_request(
        req,
        actor=actor,
        facility_id=new_facility_id,
        notes=notes or "Replaced alternative facility and re-approved proposal.",
    )
    db.session.add(
        AllocationDecision(
            request_id=req.id,
            allocation_id=new_alloc.id,
            actor_id=actor.id,
            action="Alternative replaced",
            notes=notes or f"Replaced with {new_alloc.facility.facility_code}.",
        )
    )
    db.session.commit()
    return new_alloc


def reject_request(req: AllocationRequest, *, actor: User, notes: str) -> AllocationRequest:
    if req.status not in ("Pending", "Approved"):
        raise AllocationError("Only Pending or Approved requests can be rejected.")
    if not (notes or "").strip():
        raise AllocationError("Rejection remarks are required.")
    for alloc in req.allocations:
        if alloc.status == "Approved":
            alloc.status = "Cancelled"
            alloc.cancelled_at = utcnow()
    req.status = "Rejected"
    db.session.add(
        AllocationDecision(
            request_id=req.id,
            actor_id=actor.id,
            action="Rejected",
            notes=notes.strip(),
        )
    )
    create_notification(
        req.requester_id,
        f"Request Rejected: {req.reference_code}",
        f"Your request '{req.purpose}' was rejected: {notes.strip()}",
        category="danger",
        related_request_id=req.id,
    )
    db.session.commit()
    return req


def cancel_request(req: AllocationRequest, *, actor: User, notes: str | None = None) -> AllocationRequest:
    if req.status in ("Cancelled", "Rejected"):
        raise AllocationError("Request is already closed.")
    if req.status == "Confirmed":
        raise AllocationError("Cancel the confirmed allocation booking instead.")
    for alloc in req.allocations:
        if alloc.status == "Approved":
            alloc.status = "Cancelled"
            alloc.cancelled_at = utcnow()
    req.status = "Cancelled"
    db.session.add(
        AllocationDecision(
            request_id=req.id,
            actor_id=actor.id,
            action="Cancelled",
            notes=(notes or "Request cancelled.").strip(),
        )
    )
    db.session.commit()
    return req


def cancel_allocation(alloc: Allocation, *, actor: User, notes: str | None = None) -> Allocation:
    if alloc.status == "Cancelled":
        raise AllocationError("Allocation is already cancelled.")
    alloc.status = "Cancelled"
    alloc.cancelled_at = utcnow()
    alloc.request.status = "Cancelled"
    db.session.add(
        AllocationDecision(
            request_id=alloc.request_id,
            allocation_id=alloc.id,
            actor_id=actor.id,
            action="Cancelled",
            notes=(notes or f"Confirmed booking in {alloc.facility.facility_code} cancelled.").strip(),
        )
    )
    create_notification(
        alloc.request.requester_id,
        f"Booking Cancelled: {alloc.request.reference_code}",
        f"Booking for {alloc.facility.facility_code} on {alloc.event_date} was cancelled.",
        category="warning",
        related_request_id=alloc.request_id,
        related_allocation_id=alloc.id,
    )
    db.session.commit()
    return alloc
