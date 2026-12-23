from app.extensions import db
from app.models.user import utcnow


class StudentGroup(db.Model):
    __tablename__ = "student_groups"

    id = db.Column(db.Integer, primary_key=True)
    program_id = db.Column(db.Integer, db.ForeignKey("programs.id"), nullable=False)
    academic_year_id = db.Column(db.Integer, db.ForeignKey("academic_years.id"), nullable=False)
    group_code = db.Column(db.String(48), unique=True, nullable=False, index=True)
    semester_number = db.Column(db.Integer, nullable=False)
    division = db.Column(db.String(16), nullable=False)
    expected_strength = db.Column(db.Integer, nullable=False)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    __table_args__ = (
        db.UniqueConstraint(
            "program_id", "academic_year_id", "semester_number", "division",
            name="uq_student_group_cohort",
        ),
        db.CheckConstraint("semester_number > 0", name="ck_group_semester_pos"),
        db.CheckConstraint("expected_strength > 0", name="ck_group_strength_pos"),
    )

    program = db.relationship("Program", back_populates="student_groups")
    academic_year = db.relationship("AcademicYear", back_populates="student_groups")

    @property
    def display_label(self) -> str:
        prog_code = self.program.program_code if self.program else "PROG"
        return f"{prog_code} Sem-{self.semester_number} Div-{self.division}"
