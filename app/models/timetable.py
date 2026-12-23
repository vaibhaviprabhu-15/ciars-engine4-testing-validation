from datetime import time

from app.extensions import db
from app.models.user import utcnow

DAY_NAMES = (
    (0, "Monday"),
    (1, "Tuesday"),
    (2, "Wednesday"),
    (3, "Thursday"),
    (4, "Friday"),
    (5, "Saturday"),
    (6, "Sunday"),
)

EXCEPTION_TYPES = ("Cancelled", "Replacement", "Additional")


class TimetableWorkingDay(db.Model):
    __tablename__ = "timetable_working_days"

    id = db.Column(db.Integer, primary_key=True)
    day_of_week = db.Column(db.Integer, unique=True, nullable=False)
    day_name = db.Column(db.String(16), nullable=False)
    is_working_day = db.Column(db.Boolean, nullable=False, default=True)
    day_start_time = db.Column(db.Time, nullable=False, default=time(8, 0))
    day_end_time = db.Column(db.Time, nullable=False, default=time(17, 45))


class TimetableEntry(db.Model):
    __tablename__ = "timetable_entries"

    id = db.Column(db.Integer, primary_key=True)
    academic_term_id = db.Column(db.Integer, db.ForeignKey("academic_terms.id"), nullable=False, index=True)
    program_id = db.Column(db.Integer, db.ForeignKey("programs.id"), nullable=False)
    student_group_id = db.Column(db.Integer, db.ForeignKey("student_groups.id"), nullable=False, index=True)
    subject_id = db.Column(db.Integer, db.ForeignKey("subjects.id"), nullable=False)
    facility_id = db.Column(db.Integer, db.ForeignKey("facilities.id"), nullable=False, index=True)
    day_of_week = db.Column(db.Integer, nullable=False, index=True)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    effective_start_date = db.Column(db.Date, nullable=False)
    effective_end_date = db.Column(db.Date, nullable=False)
    session_kind = db.Column(db.String(24), nullable=False, default="Lecture")
    notes = db.Column(db.String(255), nullable=True)
    version = db.Column(db.Integer, nullable=False, default=1)
    is_active = db.Column(db.Boolean, nullable=False, default=True, index=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        db.CheckConstraint("end_time > start_time", name="ck_tt_entry_time_order"),
        db.CheckConstraint("effective_end_date >= effective_start_date", name="ck_tt_entry_dates"),
        db.CheckConstraint("day_of_week >= 0 AND day_of_week <= 6", name="ck_tt_entry_dow"),
    )

    academic_term = db.relationship("AcademicTerm")
    program = db.relationship("Program")
    student_group = db.relationship("StudentGroup")
    subject = db.relationship("Subject")
    facility = db.relationship("Facility")
    created_by = db.relationship("User")
    faculty_links = db.relationship(
        "TimetableEntryFaculty", back_populates="timetable_entry", cascade="all, delete-orphan"
    )
    equipment_links = db.relationship(
        "TimetableEntryEquipment", back_populates="timetable_entry", cascade="all, delete-orphan"
    )
    exceptions = db.relationship(
        "TimetableException", back_populates="timetable_entry", cascade="all, delete-orphan"
    )
    history = db.relationship(
        "TimetableChangeHistory", back_populates="timetable_entry", cascade="all, delete-orphan"
    )


class TimetableEntryFaculty(db.Model):
    __tablename__ = "timetable_entry_faculty"

    id = db.Column(db.Integer, primary_key=True)
    timetable_entry_id = db.Column(db.Integer, db.ForeignKey("timetable_entries.id"), nullable=False)
    faculty_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)

    __table_args__ = (
        db.UniqueConstraint("timetable_entry_id", "faculty_user_id", name="uq_tt_entry_faculty"),
    )

    timetable_entry = db.relationship("TimetableEntry", back_populates="faculty_links")
    faculty_user = db.relationship("User")


class TimetableEntryEquipment(db.Model):
    __tablename__ = "timetable_entry_equipment"

    id = db.Column(db.Integer, primary_key=True)
    timetable_entry_id = db.Column(db.Integer, db.ForeignKey("timetable_entries.id"), nullable=False)
    equipment_id = db.Column(db.Integer, db.ForeignKey("equipment.id"), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)

    __table_args__ = (
        db.UniqueConstraint("timetable_entry_id", "equipment_id", name="uq_tt_entry_equip"),
        db.CheckConstraint("quantity > 0", name="ck_tt_equip_qty_pos"),
    )

    timetable_entry = db.relationship("TimetableEntry", back_populates="equipment_links")
    equipment = db.relationship("Equipment")


class TimetableException(db.Model):
    __tablename__ = "timetable_exceptions"

    id = db.Column(db.Integer, primary_key=True)
    timetable_entry_id = db.Column(db.Integer, db.ForeignKey("timetable_entries.id"), nullable=True, index=True)
    academic_term_id = db.Column(db.Integer, db.ForeignKey("academic_terms.id"), nullable=False, index=True)
    student_group_id = db.Column(db.Integer, db.ForeignKey("student_groups.id"), nullable=False, index=True)
    subject_id = db.Column(db.Integer, db.ForeignKey("subjects.id"), nullable=False)
    exception_type = db.Column(db.String(24), nullable=False)
    exception_date = db.Column(db.Date, nullable=False, index=True)
    replacement_date = db.Column(db.Date, nullable=True, index=True)
    facility_id = db.Column(db.Integer, db.ForeignKey("facilities.id"), nullable=True)
    start_time = db.Column(db.Time, nullable=True)
    end_time = db.Column(db.Time, nullable=True)
    faculty_user_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    reason = db.Column(db.String(255), nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_by_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    timetable_entry = db.relationship("TimetableEntry", back_populates="exceptions")
    academic_term = db.relationship("AcademicTerm")
    student_group = db.relationship("StudentGroup")
    subject = db.relationship("Subject")
    facility = db.relationship("Facility")
    faculty_user = db.relationship("User", foreign_keys=[faculty_user_id])
    created_by = db.relationship("User", foreign_keys=[created_by_id])

    @property
    def effective_date(self):
        if self.exception_type == "Replacement" and self.replacement_date:
            return self.replacement_date
        return self.exception_date


class TimetableChangeHistory(db.Model):
    __tablename__ = "timetable_change_history"

    id = db.Column(db.Integer, primary_key=True)
    timetable_entry_id = db.Column(db.Integer, db.ForeignKey("timetable_entries.id"), nullable=True)
    exception_id = db.Column(db.Integer, db.ForeignKey("timetable_exceptions.id"), nullable=True)
    actor_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)
    action = db.Column(db.String(64), nullable=False)
    summary = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    timetable_entry = db.relationship("TimetableEntry", back_populates="history")
    exception = db.relationship("TimetableException")
    actor = db.relationship("User")
