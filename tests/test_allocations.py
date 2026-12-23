from datetime import date, time

from app.extensions import db
from app.models import AllocationRequest, SearchLog
from app.services.allocation import (
    AllocationError,
    ConfirmationBlockedError,
    approve_request,
    cancel_allocation,
    cancel_request,
    confirm_allocation,
    create_allocation_request,
    facility_eligibility,
    get_search_analytics,
    global_search,
    log_search_event,
    recommend_alternatives,
    record_search_selection,
    reject_request,
    replace_alternative,
    score_facility,
    search_and_rank_facilities,
    select_alternative,
)
from app.services.faculty import create_faculty_account
from app.services.infrastructure import (
    assign_equipment_to_facility,
    create_equipment,
    create_facility,
    report_maintenance,
)
from tests.helpers import CiarsTestCase


class AllocationAndRankingTests(CiarsTestCase):
    def setUp(self):
        super().setUp()
        self.fac_profile = create_faculty_account(
            email="fac1@test.edu",
            full_name="Prof. Alpha",
            password="FacultyPassword1!",
            employee_code="EMP-01",
            department_id=self.dept_cse.id,
        )
        self.fac_user = self.fac_profile.user

        self.eq_proj = create_equipment(
            equipment_code="PROJ",
            equipment_name="Projector",
            category="Audio/Visual",
            total_quantity=5,
        )
        self.room_fit = create_facility(
            facility_code="R-FIT",
            facility_name="Alpha Hall",
            facility_type="Lecture Hall",
            department_id=self.dept_cse.id,
            building_name="Block A",
            floor_number=0,
            capacity=60,
            is_accessible=True,
        )
        self.room_big = create_facility(
            facility_code="R-BIG",
            facility_name="Beta Hall",
            facility_type="Lecture Hall",
            department_id=self.dept_cse.id,
            building_name="Block B",
            floor_number=2,
            capacity=200,
            is_accessible=False,
        )
        self.room_small = create_facility(
            facility_code="R-SMALL",
            facility_name="Tiny Room",
            facility_type="Lecture Hall",
            department_id=self.dept_cse.id,
            building_name="Block A",
            floor_number=0,
            capacity=20,
        )
        assign_equipment_to_facility(facility_id=self.room_fit.id, equipment_id=self.eq_proj.id, quantity=1)
        assign_equipment_to_facility(facility_id=self.room_big.id, equipment_id=self.eq_proj.id, quantity=2)

    def test_01_eligibility_filters_capacity_and_equipment_with_reasons(self):
        elig, excl = facility_eligibility(
            event_date=date(2026, 12, 16),
            start_time=time(9, 0),
            end_time=time(11, 0),
            expected_attendees=50,
            facility_type="Lecture Hall",
            equipment_reqs=[(self.eq_proj.id, 1)],
        )
        elig_codes = {f.facility_code for f in elig}
        self.assertEqual(elig_codes, {"R-FIT", "R-BIG"})
        excl_map = {e["facility"].facility_code: e["reasons"] for e in excl}
        self.assertIn("R-SMALL", excl_map)
        self.assertTrue(any("Capacity 20" in r for r in excl_map["R-SMALL"]))

    def test_02_eligibility_excludes_open_maintenance(self):
        report_maintenance(
            reported_by_id=self.admin.id,
            facility_id=self.room_fit.id,
            title="Broken Chair",
            description="Needs repair",
        )
        elig, excl = facility_eligibility(
            event_date=date(2026, 12, 16),
            start_time=time(9, 0),
            end_time=time(11, 0),
            expected_attendees=50,
            facility_type="Lecture Hall",
        )
        self.assertEqual([f.facility_code for f in elig], ["R-BIG"])
        self.assertTrue(any("open maintenance" in r for r in excl[0]["reasons"]))

    def test_03_weighted_scoring_exact_50_30_20(self):
        s_fit = score_facility(
            self.room_fit,
            expected_attendees=50,
            preferred_building="Block A",
            equipment_reqs=[(self.eq_proj.id, 1)],
        )
        self.assertEqual(s_fit["score"], 100.0)
        s_big = score_facility(
            self.room_big,
            expected_attendees=50,
            preferred_building="Block A",
            equipment_reqs=[(self.eq_proj.id, 1)],
        )
        # Equipment=50, Capacity=(50*1.25/200)*30 = 9.375 -> 9.38, Building=0
        self.assertAlmostEqual(s_big["score"], 59.38, places=2)

    def test_04_custom_weights_normalization_and_accessibility_profile(self):
        res = search_and_rank_facilities(
            event_date=date(2026, 12, 16),
            start_time=time(9, 0),
            end_time=time(11, 0),
            expected_attendees=50,
            facility_type="Lecture Hall",
            ranking_profile="custom",
            custom_weights={"equipment": 1, "capacity": 1, "building": 0, "accessibility": 2},
        )
        self.assertAlmostEqual(sum(res["weights"].values()), 100.0, places=1)
        self.assertEqual(res["ranked"][0]["facility"].facility_code, "R-FIT")

    def test_05_multi_factor_extended_signals(self):
        scored = score_facility(
            self.room_fit,
            expected_attendees=50,
            preferred_building="Block A",
            equipment_reqs=[(self.eq_proj.id, 1)],
            extended_signals=True,
        )
        self.assertIn("signals", scored)
        self.assertGreater(scored["signals"]["load_balance_bonus"], 0)
        self.assertLessEqual(scored["score"], 100.0)

    def test_06_near_miss_fallback_when_zero_exact_matches(self):
        # Request 300 attendees (none fit), or request conflicting slot -> test time shift fallback
        req = create_allocation_request(
            requester=self.fac_user,
            department_id=self.dept_cse.id,
            facility_type="Lecture Hall",
            purpose="Keynote",
            event_date=date(2026, 12, 16),
            start_time=time(10, 0),
            end_time=time(11, 0),
            expected_attendees=50,
            requested_facility_id=self.room_fit.id,
        )
        alloc = approve_request(req, actor=self.admin)
        confirm_allocation(alloc, actor=self.admin)

        # Book R-BIG too at 10:00-11:00
        req2 = create_allocation_request(
            requester=self.fac_user,
            department_id=self.dept_cse.id,
            facility_type="Lecture Hall",
            purpose="Workshop",
            event_date=date(2026, 12, 16),
            start_time=time(10, 0),
            end_time=time(11, 0),
            expected_attendees=50,
            requested_facility_id=self.room_big.id,
        )
        alloc2 = approve_request(req2, actor=self.admin)
        confirm_allocation(alloc2, actor=self.admin)

        # Now search at 10:00-11:00 -> 0 exact matches, fallback should suggest shifted slots!
        res = search_and_rank_facilities(
            event_date=date(2026, 12, 16),
            start_time=time(10, 0),
            end_time=time(11, 0),
            expected_attendees=50,
            facility_type="Lecture Hall",
        )
        self.assertEqual(len(res["ranked"]), 0)
        self.assertGreater(len(res["fallback"]), 0)
        self.assertIn("Starts", res["fallback"][0]["relaxation_badge"])

    def test_07_two_step_approve_and_confirm_creates_audit_trail(self):
        req = create_allocation_request(
            requester=self.fac_user,
            department_id=self.dept_cse.id,
            facility_type="Lecture Hall",
            purpose="Seminar",
            event_date=date(2026, 12, 17),
            start_time=time(14, 0),
            end_time=time(15, 0),
            expected_attendees=50,
            requested_facility_id=self.room_fit.id,
        )
        self.assertTrue(req.reference_code.startswith("CIARS-20261217-"))
        alloc = approve_request(req, actor=self.admin)
        self.assertEqual(req.status, "Approved")
        confirm_allocation(alloc, actor=self.admin)
        self.assertEqual(req.status, "Confirmed")
        self.assertEqual(alloc.status, "Confirmed")
        actions = [d.action for d in req.decisions]
        self.assertEqual(actions, ["Requested", "Approved", "Confirmed"])

    def test_08_confirmation_blocked_by_maintenance_notifies_and_logs(self):
        req = create_allocation_request(
            requester=self.fac_user,
            department_id=self.dept_cse.id,
            facility_type="Lecture Hall",
            purpose="Lab Talk",
            event_date=date(2026, 12, 18),
            start_time=time(11, 0),
            end_time=time(12, 0),
            expected_attendees=50,
            requested_facility_id=self.room_fit.id,
        )
        alloc = approve_request(req, actor=self.admin)
        report_maintenance(
            reported_by_id=self.admin.id,
            facility_id=self.room_fit.id,
            title="Projector Failed",
            description="Lamp out",
        )
        with self.assertRaises(ConfirmationBlockedError):
            confirm_allocation(alloc, actor=self.admin)
        self.assertIn("Confirmation blocked", [d.action for d in req.decisions])

    def test_09_select_alternative_returns_approved_to_pending(self):
        req = create_allocation_request(
            requester=self.fac_user,
            department_id=self.dept_cse.id,
            facility_type="Lecture Hall",
            purpose="Guest Lecture",
            event_date=date(2026, 12, 18),
            start_time=time(11, 0),
            end_time=time(12, 0),
            expected_attendees=50,
            requested_facility_id=self.room_fit.id,
        )
        approve_request(req, actor=self.admin)
        select_alternative(req, facility_id=self.room_big.id, actor=self.fac_user)
        self.assertEqual(req.status, "Pending")
        self.assertEqual(req.selected_facility_id, self.room_big.id)

    def test_10_recommend_alternatives_surfaces_pending_demand(self):
        req1 = create_allocation_request(
            requester=self.fac_user,
            department_id=self.dept_cse.id,
            facility_type="Lecture Hall",
            purpose="Talk 1",
            event_date=date(2026, 12, 19),
            start_time=time(9, 0),
            end_time=time(10, 0),
            expected_attendees=50,
            requested_facility_id=self.room_big.id,
        )
        req2 = create_allocation_request(
            requester=self.fac_user,
            department_id=self.dept_cse.id,
            facility_type="Lecture Hall",
            purpose="Talk 2",
            event_date=date(2026, 12, 19),
            start_time=time(9, 0),
            end_time=time(10, 0),
            expected_attendees=50,
            requested_facility_id=self.room_fit.id,
        )
        rec = recommend_alternatives(req2)
        self.assertEqual(rec["ranked"][0]["facility"].id, self.room_big.id)
        self.assertEqual(rec["ranked"][0]["pending_request_count"], 1)

    def test_11_replace_reject_and_cancel_workflows(self):
        req = create_allocation_request(
            requester=self.fac_user,
            department_id=self.dept_cse.id,
            facility_type="Lecture Hall",
            purpose="Review",
            event_date=date(2026, 12, 21),
            start_time=time(15, 0),
            end_time=time(16, 0),
            expected_attendees=50,
            requested_facility_id=self.room_fit.id,
        )
        approve_request(req, actor=self.admin)
        new_alloc = replace_alternative(req, new_facility_id=self.room_big.id, actor=self.admin)
        self.assertEqual(new_alloc.facility_id, self.room_big.id)
        confirm_allocation(new_alloc, actor=self.admin)
        cancel_allocation(new_alloc, actor=self.admin)
        self.assertEqual(req.status, "Cancelled")

        req2 = create_allocation_request(
            requester=self.fac_user,
            department_id=self.dept_cse.id,
            facility_type="Lecture Hall",
            purpose="Reject Test",
            event_date=date(2026, 12, 22),
            start_time=time(15, 0),
            end_time=time(16, 0),
            expected_attendees=50,
            requested_facility_id=self.room_fit.id,
        )
        with self.assertRaises(AllocationError):
            reject_request(req2, actor=self.admin, notes=" ")
        reject_request(req2, actor=self.admin, notes="Outside schedule")
        self.assertEqual(req2.status, "Rejected")

    def test_12_search_analytics_and_mrr(self):
        s1 = log_search_event(
            user_id=self.fac_user.id,
            search_type="availability",
            query_summary="Q1",
            ranking_profile="balanced",
            weights={"equipment": 50, "capacity": 30, "building": 20},
            eligible_count=2,
            excluded_count=1,
            fallback_count=0,
            top_facility_id=self.room_fit.id,
        )
        record_search_selection(s1.id, selected_facility_id=self.room_fit.id, selected_rank=1)
        s2 = log_search_event(
            user_id=self.fac_user.id,
            search_type="availability",
            query_summary="Q2",
            ranking_profile="balanced",
            weights={"equipment": 50, "capacity": 30, "building": 20},
            eligible_count=2,
            excluded_count=1,
            fallback_count=0,
            top_facility_id=self.room_fit.id,
        )
        record_search_selection(s2.id, selected_facility_id=self.room_big.id, selected_rank=2)
        metrics = get_search_analytics()
        self.assertEqual(metrics["total_searches"], 2)
        self.assertAlmostEqual(metrics["mrr"], 0.75, places=2)
        self.assertEqual(metrics["top1_hit_rate"], 50.0)

    def test_13_global_search_respects_role_scoping(self):
        create_allocation_request(
            requester=self.admin,
            department_id=self.dept_cse.id,
            facility_type="Lecture Hall",
            purpose="Secret Admin Summit",
            event_date=date(2026, 12, 23),
            start_time=time(9, 0),
            end_time=time(10, 0),
            expected_attendees=30,
            requested_facility_id=self.room_fit.id,
        )
        fac_results = global_search("Secret Admin Summit", self.fac_user)
        self.assertEqual(len(fac_results), 0)
        adm_results = global_search("Secret Admin Summit", self.admin)
        self.assertEqual(len(adm_results), 1)
