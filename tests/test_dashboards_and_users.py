from app.models import User
from app.services.seed import seed_demo_data
from tests.helpers import CiarsTestCase


class DashboardsAndUsersTests(CiarsTestCase):
    def test_01_all_role_dashboards_render_real_data(self):
        self.login_as("coord@test.edu", "CoordPassword123!")
        r_coord = self.client.get("/dashboard/coordinator")
        self.assertEqual(r_coord.status_code, 200)
        self.assertIn(b"Resource &amp; Timetable Coordinator", r_coord.data)
        self.logout()

        self.login_as("maint@test.edu", "MaintPassword123!")
        r_maint = self.client.get("/dashboard/maintenance")
        self.assertEqual(r_maint.status_code, 200)
        self.assertIn(b"Maintenance &amp; Finance Workspace", r_maint.data)
        self.logout()

        self.login_as("viewer@test.edu", "ViewerPassword123!")
        r_mgmt = self.client.get("/dashboard/management")
        self.assertEqual(r_mgmt.status_code, 200)
        self.assertIn(b"Search &amp; Ranking Evaluation", r_mgmt.data)

    def test_02_admin_staff_user_management(self):
        self.login_as("admin@test.edu", "AdminPassword123!")
        r_create = self.client.post(
            "/users/new",
            data={
                "full_name": "New Viewer",
                "email": "newviewer@test.edu",
                "role_name": "Management Viewer",
                "department_id": self.dept_cse.id,
                "password": "ViewerPassword99!",
            },
            follow_redirects=True,
        )
        self.assertEqual(r_create.status_code, 200)
        u = User.query.filter_by(email="newviewer@test.edu").first()
        self.assertIsNotNone(u)
        self.client.post(f"/users/{u.id}/toggle", follow_redirects=True)
        self.assertFalse(u.is_active)

    def test_03_seed_demo_is_idempotent(self):
        s1 = seed_demo_data()
        s2 = seed_demo_data()
        self.assertEqual(s1, s2)
        self.assertGreaterEqual(s2["facilities"], 8)
        self.assertGreaterEqual(s2["requests"], 2)

    def test_04_availability_compare_and_global_search_routes(self):
        seed_demo_data()
        self.login_as("admin@ciars.edu", "AdminPass1234!")
        r_avail = self.client.post(
            "/allocations/availability",
            data={
                "event_date": "2026-12-24",
                "start_time": "10:30",
                "end_time": "12:00",
                "expected_attendees": 60,
                "facility_type": "Lecture Hall",
                "preferred_building": "Academic Block A",
                "ranking_profile": "balanced",
                "sort_by": "score",
            },
        )
        self.assertEqual(r_avail.status_code, 200)
        self.assertIn(b"Turing Lecture Hall", r_avail.data)
        r_cmp = self.client.get("/allocations/compare?facility_id=1&facility_id=2&expected_attendees=60")
        self.assertEqual(r_cmp.status_code, 200)
        self.assertIn(b"Side-by-Side Facility Comparison", r_cmp.data)
        r_search = self.client.get("/search?q=Turing")
        self.assertEqual(r_search.status_code, 200)
        self.assertIn(b"Turing Lecture Hall", r_search.data)

    def test_05_student_dashboard_timetable_changes_and_lecturers(self):
        seed_demo_data()
        self.logout()
        r_login = self.login_as("student@ciars.edu", "Student123!")
        self.assertEqual(r_login.status_code, 200)
        self.assertIn(b"Student Dashboard", r_login.data)
        self.assertIn(b"BCA-S5-A", r_login.data)
        self.assertIn(b"Asst.Prof. Neha Banahattimath", r_login.data)
        self.assertIn(b"Big Data Analytics", r_login.data)
        self.assertIn(b"Industry Readiness &amp; Leadership Skills Workshop", r_login.data)

        # Student can view timetable & export CSV, but cannot access admin/request routes
        r_tt = self.client.get("/timetable/?date=2026-12-15")
        self.assertEqual(r_tt.status_code, 200)
        self.assertIn(b"BDA-NB", r_tt.data)
        self.assertEqual(self.client.get("/allocations/requests/new").status_code, 403)
        self.assertEqual(self.client.get("/users/").status_code, 403)
