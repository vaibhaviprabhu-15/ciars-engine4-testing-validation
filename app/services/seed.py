from datetime import date, time, timedelta
from decimal import Decimal

from app.extensions import db
from app.models import (
    AcademicTerm,
    AcademicYear,
    AllocationRequest,
    Department,
    Equipment,
    Facility,
    FacilityEquipment,
    FacultyProfile,
    MaintenanceRecord,
    Program,
    SearchLog,
    StudentGroup,
    StudentProfile,
    Subject,
    TimetableEntry,
    TimetableException,
    User,
)
from app.services.academic_foundation import (
    create_academic_term,
    create_academic_year,
    create_program,
    create_student_group,
    create_subject,
)
from app.services.allocation import (
    approve_request,
    confirm_allocation,
    create_allocation_request,
    log_search_event,
    record_search_selection,
)
from app.services.authorization import (
    ROLE_ADMIN,
    ROLE_COORDINATOR,
    ROLE_MAINTENANCE,
    ROLE_STUDENT,
    ROLE_VIEWER,
)
from app.services.faculty import create_faculty_account
from app.services.infrastructure import (
    assign_equipment_to_facility,
    create_equipment,
    create_facility,
    report_maintenance,
)
from app.services.setup import create_user_account, seed_default_departments, seed_roles, seed_working_days
from app.services.timetable import create_timetable_entry, create_timetable_exception


def seed_demo_data() -> dict:
    """Populate realistic sample data across all CIARS modules (idempotent)."""
    seed_roles()
    seed_default_departments()
    seed_working_days()
    db.session.commit()

    cse = Department.query.filter_by(code="CSE").first()
    ece = Department.query.filter_by(code="ECE").first()
    admin_dept = Department.query.filter_by(code="ADMIN").first()
    bca = Department.query.filter_by(code="BCA").first()
    if not bca:
        bca = Department(code="BCA", name="Bachelor of Computer Applications", is_active=True)
        db.session.add(bca)
        db.session.flush()

    # Demo staff accounts
    demo_users = [
        ("admin@ciars.edu", "Dr. System Admin", "AdminPass1234!", ROLE_ADMIN, admin_dept.id),
        ("coordinator@ciars.edu", "Meera Kulkarni", "CoordPass1234!", ROLE_COORDINATOR, cse.id),
        ("maintenance@ciars.edu", "Ramesh Verma", "MaintPass1234!", ROLE_MAINTENANCE, admin_dept.id),
        ("viewer@ciars.edu", "Dean Arvind Rao", "ViewerPass1234!", ROLE_VIEWER, admin_dept.id),
    ]
    for email, name, pwd, role_name, dept_id in demo_users:
        if not User.query.filter_by(email=email).first():
            create_user_account(
                email=email,
                full_name=name,
                password=pwd,
                role_name=role_name,
                department_id=dept_id,
                min_password_len=8,
            )
    db.session.commit()

    admin_user = User.query.filter_by(email="admin@ciars.edu").first()

    # Demo faculty accounts (including 5th Sem BCA Timetable faculty)
    faculty_specs = [
        ("sharma@ciars.edu", "Prof. Ananya Sharma", "Faculty123!", "FAC-CSE-01", cse.id, "Associate Professor", "Distributed Systems"),
        ("patel@ciars.edu", "Prof. Vikram Patel", "Faculty123!", "FAC-CSE-02", cse.id, "Assistant Professor", "Machine Learning"),
        ("nair@ciars.edu", "Prof. Priya Nair", "Faculty123!", "FAC-ECE-01", ece.id, "Professor", "VLSI Design"),
        ("neha.banahattimath@ciars.edu", "Asst.Prof. Neha Banahattimath", "Faculty123!", "FAC-BCA-NB", bca.id, "Assistant Professor", "Big Data Analytics"),
        ("megha.hooli@ciars.edu", "Asst.Prof. Megha Hooli", "Faculty123!", "FAC-BCA-MH", bca.id, "Assistant Professor", "Cloud Computing"),
        ("hemalatha.p@ciars.edu", "Asst.Prof. Hemalatha P", "Faculty123!", "FAC-BCA-HJP", bca.id, "Assistant Professor", "Cyber Security"),
        ("rashmi.hiremath@ciars.edu", "Asst.Prof. Rashmi Hiremath", "Faculty123!", "FAC-BCA-RH", bca.id, "Assistant Professor", "Deep Learning"),
        ("anusha.hiremath@ciars.edu", "Asst.Prof. Anusha Hiremath", "Faculty123!", "FAC-BCA-AH", bca.id, "Assistant Professor", "Gen-AI"),
        ("lalita.ekalaspur@ciars.edu", "Asst.Prof. Lalita Ekalaspur", "Faculty123!", "FAC-BCA-LE", bca.id, "Assistant Professor", "Gen-AI"),
        ("pavan.vadavi@ciars.edu", "Asst.Prof. Pavan Vadavi", "Faculty123!", "FAC-BCA-PV", bca.id, "Assistant Professor", "Advance Java Programming"),
        ("shivayogi.hubblikar@ciars.edu", "Asst.Prof. Shivayogi Hubblikar", "Faculty123!", "FAC-BCA-SH", bca.id, "Assistant Professor", "Mini Project"),
        ("sanju.s@ciars.edu", "Asst.Prof. Sanju S", "Faculty123!", "FAC-BCA-SS", bca.id, "Assistant Professor", "Mini Project"),
        ("hrt@ciars.edu", "HRT Faculty", "Faculty123!", "FAC-BCA-HRT", bca.id, "Trainer", "Industry Readiness and Leadership Skills"),
    ]
    for email, name, pwd, code, dept_id, desig, spec in faculty_specs:
        if not User.query.filter_by(email=email).first():
            create_faculty_account(
                email=email,
                full_name=name,
                password=pwd,
                employee_code=code,
                department_id=dept_id,
                designation=desig,
                specialization=spec,
            )

    sharma = User.query.filter_by(email="sharma@ciars.edu").first()
    patel = User.query.filter_by(email="patel@ciars.edu").first()
    nair = User.query.filter_by(email="nair@ciars.edu").first()
    fac_nb = User.query.filter_by(email="neha.banahattimath@ciars.edu").first()
    fac_mh = User.query.filter_by(email="megha.hooli@ciars.edu").first()
    fac_hjp = User.query.filter_by(email="hemalatha.p@ciars.edu").first()
    fac_rh = User.query.filter_by(email="rashmi.hiremath@ciars.edu").first()
    fac_ah = User.query.filter_by(email="anusha.hiremath@ciars.edu").first()
    fac_le = User.query.filter_by(email="lalita.ekalaspur@ciars.edu").first()
    fac_pv = User.query.filter_by(email="pavan.vadavi@ciars.edu").first()
    fac_sh = User.query.filter_by(email="shivayogi.hubblikar@ciars.edu").first()
    fac_ss = User.query.filter_by(email="sanju.s@ciars.edu").first()
    fac_hrt = User.query.filter_by(email="hrt@ciars.edu").first()

    # Facilities
    fac_specs = [
        ("LHC301", "LHC-301 Lecture Hall", "Lecture Hall", bca.id, "Lecture Hall Complex", 3, 75, True, "Operational"),
        ("LHC207", "LHC-207 BDA Lab", "Computer Lab", bca.id, "Lecture Hall Complex", 2, 70, True, "Operational"),
        ("CSE-LH1", "Turing Lecture Hall", "Lecture Hall", cse.id, "Academic Block A", 0, 70, True, "Operational"),
        ("CSE-LH2", "Lovelace Lecture Hall", "Lecture Hall", cse.id, "Academic Block A", 1, 90, True, "Operational"),
        ("CSE-LH3", "Dijkstra Hall", "Lecture Hall", cse.id, "Academic Block B", 2, 120, False, "Operational"),
        ("CSE-LAB1", "AI & Systems Lab", "Computer Lab", cse.id, "Academic Block A", 1, 65, True, "Operational"),
        ("CSE-SEM1", "Innovation Seminar Room", "Seminar Room", cse.id, "Academic Block B", 0, 40, True, "Operational"),
        ("ECE-LH1", "Maxwell Lecture Hall", "Lecture Hall", ece.id, "Academic Block B", 0, 65, True, "Operational"),
        ("ECE-LAB1", "Embedded & VLSI Lab", "Science Lab", ece.id, "Academic Block B", 1, 50, False, "Under Maintenance"),
        ("CENT-AUD", "Main Auditorium", "Auditorium", admin_dept.id, "Central Pavilion", 0, 250, True, "Operational"),
    ]
    for code, name, ftype, dept_id, bldg, floor, cap, acc, status in fac_specs:
        if not Facility.query.filter_by(facility_code=code).first():
            create_facility(
                facility_code=code,
                facility_name=name,
                facility_type=ftype,
                department_id=dept_id,
                building_name=bldg,
                floor_number=floor,
                capacity=cap,
                is_accessible=acc,
                operational_status=status,
            )

    # Equipment
    eq_specs = [
        ("EQ-PROJ", "4K Laser Projector", "Audio/Visual", 12, "Good"),
        ("EQ-MIC", "Wireless Collar Microphone", "Audio/Visual", 15, "Good"),
        ("EQ-SMART", "Interactive Smart Board", "Audio/Visual", 6, "Fair"),
        ("EQ-PC", "GPU Workstation", "Computing", 70, "Good"),
    ]
    for code, name, cat, qty, cond in eq_specs:
        if not Equipment.query.filter_by(equipment_code=code).first():
            create_equipment(
                equipment_code=code,
                equipment_name=name,
                category=cat,
                total_quantity=qty,
                condition_status=cond,
            )

    proj = Equipment.query.filter_by(equipment_code="EQ-PROJ").first()
    mic = Equipment.query.filter_by(equipment_code="EQ-MIC").first()
    smart = Equipment.query.filter_by(equipment_code="EQ-SMART").first()
    pc = Equipment.query.filter_by(equipment_code="EQ-PC").first()

    lhc301 = Facility.query.filter_by(facility_code="LHC301").first()
    lhc207 = Facility.query.filter_by(facility_code="LHC207").first()
    lh1 = Facility.query.filter_by(facility_code="CSE-LH1").first()
    lh2 = Facility.query.filter_by(facility_code="CSE-LH2").first()
    lh3 = Facility.query.filter_by(facility_code="CSE-LH3").first()
    lab1 = Facility.query.filter_by(facility_code="CSE-LAB1").first()
    sem1 = Facility.query.filter_by(facility_code="CSE-SEM1").first()
    ece_lh1 = Facility.query.filter_by(facility_code="ECE-LH1").first()
    ece_lab1 = Facility.query.filter_by(facility_code="ECE-LAB1").first()

    assignments = [
        (lhc301, proj, 1), (lhc301, mic, 1),
        (lhc207, proj, 1), (lhc207, pc, 10),
        (lh1, proj, 1), (lh1, mic, 2), (lh1, smart, 1),
        (lh2, proj, 1), (lh2, mic, 1),
        (lh3, proj, 2), (lh3, mic, 2),
        (lab1, proj, 1), (lab1, pc, 60),
        (sem1, smart, 1), (sem1, mic, 1),
        (ece_lh1, proj, 1), (ece_lh1, mic, 1),
    ]
    for fac, eq, qty in assignments:
        if not FacilityEquipment.query.filter_by(facility_id=fac.id, equipment_id=eq.id).first():
            assign_equipment_to_facility(facility_id=fac.id, equipment_id=eq.id, quantity=qty)

    # Maintenance ticket on ECE-LAB1
    if MaintenanceRecord.query.count() == 0:
        report_maintenance(
            reported_by_id=nair.id,
            facility_id=ece_lab1.id,
            title="Power distribution unit inspection",
            description="Scheduled voltage stabilizer replacement in Embedded Lab.",
            priority="High",
            estimated_cost=Decimal("12500.00"),
            vendor="VoltGuard Services",
        )

    # Academic foundation
    year = AcademicYear.query.filter_by(year_label="2026-27").first()
    if not year:
        year = create_academic_year(
            year_label="2026-27",
            start_date=date(2026, 7, 1),
            end_date=date(2027, 6, 30),
            is_current=True,
        )
    term = AcademicTerm.query.filter_by(academic_year_id=year.id, term_code="ODD-2026").first()
    if not term:
        term = create_academic_term(
            academic_year_id=year.id,
            term_code="ODD-2026",
            term_name="Odd Semester 2026",
            start_date=date(2026, 8, 1),
            end_date=date(2026, 12, 31),
            is_current=True,
        )
    prog_cse = Program.query.filter_by(program_code="BTECH-CSE").first()
    if not prog_cse:
        prog_cse = create_program(
            department_id=cse.id,
            program_code="BTECH-CSE",
            program_name="B.Tech Computer Science & Engineering",
            duration_semesters=8,
        )
    grp_a = StudentGroup.query.filter_by(group_code="CSE-S5-A").first()
    if not grp_a:
        grp_a = create_student_group(
            program_id=prog_cse.id,
            academic_year_id=year.id,
            group_code="CSE-S5-A",
            semester_number=5,
            division="A",
            expected_strength=60,
        )
    subj_ds = Subject.query.filter_by(subject_code="CS501").first()
    if not subj_ds:
        subj_ds = create_subject(
            department_id=cse.id,
            program_id=prog_cse.id,
            subject_code="CS501",
            subject_name="Distributed Systems",
            semester_number=5,
            credits=4,
            session_type="Lecture",
        )
    subj_ml = Subject.query.filter_by(subject_code="CS502").first()
    if not subj_ml:
        subj_ml = create_subject(
            department_id=cse.id,
            program_id=prog_cse.id,
            subject_code="CS502",
            subject_name="Machine Learning Lab",
            semester_number=5,
            credits=2,
            session_type="Lab",
        )

    if TimetableEntry.query.count() == 0:
        create_timetable_entry(
            academic_term_id=term.id,
            program_id=prog_cse.id,
            student_group_id=grp_a.id,
            subject_id=subj_ds.id,
            facility_id=lh1.id,
            day_of_week=0,
            start_time=time(9, 0),
            end_time=time(10, 0),
            effective_start_date=term.start_date,
            effective_end_date=term.end_date,
            faculty_user_ids=[sharma.id],
            session_kind="Lecture",
            actor_id=admin_user.id,
        )
        create_timetable_entry(
            academic_term_id=term.id,
            program_id=prog_cse.id,
            student_group_id=grp_a.id,
            subject_id=subj_ml.id,
            facility_id=lab1.id,
            day_of_week=2,
            start_time=time(10, 15),
            end_time=time(12, 15),
            effective_start_date=term.start_date,
            effective_end_date=term.end_date,
            faculty_user_ids=[patel.id],
            session_kind="Lab",
            actor_id=admin_user.id,
        )

    # 5th Semester BCA Division A Timetable (2026-09-07 to 2026-12-29)
    prog_bca = Program.query.filter_by(program_code="BCA").first()
    if not prog_bca:
        prog_bca = create_program(
            department_id=bca.id,
            program_code="BCA",
            program_name="Bachelor of Computer Applications",
            duration_semesters=6,
        )
    grp_bca = StudentGroup.query.filter_by(group_code="BCA-S5-A").first()
    if not grp_bca:
        grp_bca = create_student_group(
            program_id=prog_bca.id,
            academic_year_id=year.id,
            group_code="BCA-S5-A",
            semester_number=5,
            division="A",
            expected_strength=60,
        )

    bca_subject_specs = [
        ("26EBCC301", "Big Data Analytics", "Lecture"),
        ("26EBCC302", "Cloud Computing", "Lecture"),
        ("26EBCC303", "Cyber Security", "Lecture"),
        ("26EBCE301", "Deep Learning", "Lecture"),
        ("26EBCC304", "Gen-AI", "Lecture"),
        ("26EBCE306", "Advance Java Programming", "Lecture"),
        ("26EBCP301", "Mini Project", "Lab"),
        ("23EHSH301", "Industry Readiness and Leadership Skills", "Lecture"),
    ]
    bca_subjects = {}
    for code, name, stype in bca_subject_specs:
        s = Subject.query.filter_by(subject_code=code).first()
        if not s:
            s = create_subject(
                department_id=bca.id,
                program_id=prog_bca.id,
                subject_code=code,
                subject_name=name,
                semester_number=5,
                credits=4 if stype == "Lecture" else 2,
                session_type=stype,
            )
        bca_subjects[code] = s

    if TimetableEntry.query.filter_by(student_group_id=grp_bca.id).count() == 0:
        eff_start = date(2026, 9, 7)
        eff_end = date(2026, 12, 29)
        bca_slots = [
            # Monday
            (0, time(8, 0), time(9, 0), "26EBCC301", lhc301, [fac_nb.id], "Lecture", "BDA-NB"),
            (0, time(9, 0), time(10, 0), "26EBCC302", lhc301, [fac_mh.id], "Lecture", "CC-MH"),
            (0, time(10, 15), time(11, 15), "26EBCC303", lhc301, [fac_hjp.id], "Lecture", "CS-HJP"),
            (0, time(11, 15), time(12, 15), "26EBCE301", lhc301, [fac_rh.id], "Lecture", "DL-RH"),
            (0, time(12, 30), time(13, 30), "26EBCE306", lhc301, [fac_pv.id], "Lecture", "AJP-PV"),
            # Tuesday
            (1, time(8, 0), time(9, 0), "26EBCC302", lhc301, [fac_mh.id], "Lecture", "CC-MH"),
            (1, time(9, 0), time(10, 0), "26EBCC301", lhc301, [fac_nb.id], "Lecture", "BDA-NB"),
            (1, time(10, 15), time(11, 15), "26EBCE301", lhc301, [fac_rh.id], "Lecture", "DL-RH"),
            (1, time(11, 15), time(12, 15), "26EBCC303", lhc301, [fac_hjp.id], "Lecture", "CS-HJP"),
            # Wednesday
            (2, time(8, 0), time(9, 0), "26EBCC303", lhc301, [fac_hjp.id], "Lecture", "CS-HJP"),
            (2, time(9, 0), time(10, 0), "26EBCE301", lhc301, [fac_rh.id], "Lecture", "DL-RH"),
            (2, time(10, 15), time(12, 15), "26EBCC301", lhc207, [fac_nb.id], "Lab", "BDA LAB-NB"),
            (2, time(13, 30), time(17, 45), "26EBCP301", lhc301, [fac_sh.id, fac_ss.id], "Lab", "Mini Project-SH,SS"),
            # Thursday
            (3, time(8, 0), time(9, 0), "26EBCE306", lhc301, [fac_pv.id], "Lecture", "AJP-PV"),
            (3, time(9, 0), time(10, 0), "26EBCC304", lhc301, [fac_ah.id], "Lecture", "GENAI-AH"),
            (3, time(10, 15), time(11, 15), "26EBCC302", lhc301, [fac_mh.id], "Lecture", "CC-MH"),
            (3, time(11, 15), time(12, 15), "26EBCC301", lhc301, [fac_nb.id], "Lecture", "BDA-NB"),
            # Friday
            (4, time(9, 0), time(10, 0), "26EBCE306", lhc301, [fac_pv.id], "Lecture", "AJP-PV"),
            (4, time(10, 15), time(12, 15), "26EBCC302", lhc301, [fac_mh.id], "Lab", "CC LAB-MH"),
            (4, time(12, 30), time(13, 30), "26EBCC304", lhc301, [fac_ah.id], "Lecture", "GENAI-AH"),
            # Saturday
            (5, time(8, 0), time(10, 0), "26EBCC304", lhc301, [fac_ah.id, fac_le.id], "Lab", "GENAI LAB-AH,LE"),
            (5, time(10, 15), time(11, 15), "26EBCC304", lhc301, [fac_ah.id, fac_le.id], "Lab", "GENAI LAB-AH,LE"),
        ]
        for dow, s_t, e_t, subj_code, room, fids, skind, label in bca_slots:
            create_timetable_entry(
                academic_term_id=term.id,
                program_id=prog_bca.id,
                student_group_id=grp_bca.id,
                subject_id=bca_subjects[subj_code].id,
                facility_id=room.id,
                day_of_week=dow,
                start_time=s_t,
                end_time=e_t,
                effective_start_date=eff_start,
                effective_end_date=eff_end,
                faculty_user_ids=fids,
                session_kind=skind,
                notes=label,
                actor_id=admin_user.id,
            )

    if TimetableException.query.filter_by(student_group_id=grp_bca.id).count() == 0:
        create_timetable_exception(
            exception_type="Additional",
            academic_term_id=term.id,
            student_group_id=grp_bca.id,
            subject_id=bca_subjects["23EHSH301"].id,
            exception_date=date(2026, 12, 17),
            facility_id=lhc301.id,
            start_time=time(14, 45),
            end_time=time(15, 45),
            faculty_user_id=fac_hrt.id if fac_hrt else None,
            reason="Industry Readiness & Leadership Skills Workshop",
            actor_id=admin_user.id,
        )

    # Demo Student account linked to 5th Sem BCA Div A
    if not User.query.filter_by(email="student@ciars.edu").first():
        stu_user = create_user_account(
            email="student@ciars.edu",
            full_name="Aarav Desai",
            password="Student123!",
            role_name=ROLE_STUDENT,
            department_id=bca.id,
            min_password_len=8,
        )
        db.session.add(
            StudentProfile(
                user_id=stu_user.id,
                roll_number="24BCA001",
                program_id=prog_bca.id,
                student_group_id=grp_bca.id,
            )
        )
        db.session.commit()

    # Sample Allocation Requests & Search Logs
    if AllocationRequest.query.count() == 0:
        target_d = date.today() + timedelta(days=3)
        if target_d.weekday() == 6:
            target_d += timedelta(days=1)
        req1 = create_allocation_request(
            requester=sharma,
            department_id=cse.id,
            facility_type="Lecture Hall",
            purpose="Guest Talk on Cloud Consensus",
            event_date=target_d,
            start_time=time(14, 0),
            end_time=time(16, 0),
            expected_attendees=60,
            requested_facility_id=lh1.id,
            preferred_building="Academic Block A",
            equipment_reqs=[(proj.id, 1), (mic.id, 1)],
        )
        alloc1 = approve_request(req1, actor=admin_user)
        confirm_allocation(alloc1, actor=admin_user)

        create_allocation_request(
            requester=patel,
            department_id=cse.id,
            facility_type="Lecture Hall",
            purpose="Department Hackathon Briefing",
            event_date=target_d + timedelta(days=1),
            start_time=time(11, 0),
            end_time=time(13, 0),
            expected_attendees=80,
            requested_facility_id=lh2.id,
            preferred_building="Academic Block A",
            equipment_reqs=[(proj.id, 1)],
        )

    if SearchLog.query.count() == 0:
        slog = log_search_event(
            user_id=sharma.id,
            search_type="availability",
            query_summary="Lecture Hall | 60 attendees | Academic Block A",
            ranking_profile="balanced",
            weights={"equipment": 50.0, "capacity": 30.0, "building": 20.0, "accessibility": 0.0},
            eligible_count=3,
            excluded_count=5,
            fallback_count=0,
            top_facility_id=lh1.id,
        )
        record_search_selection(slog.id, selected_facility_id=lh1.id, selected_rank=1)

    return {
        "departments": Department.query.count(),
        "facilities": Facility.query.count(),
        "equipment": Equipment.query.count(),
        "users": User.query.count(),
        "timetable_entries": TimetableEntry.query.count(),
        "requests": AllocationRequest.query.count(),
    }
