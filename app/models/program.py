from app.extensions import db
from app.models.user import utcnow


class Program(db.Model):
    __tablename__ = "programs"

    id = db.Column(db.Integer, primary_key=True)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=False)
    program_code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    program_name = db.Column(db.String(140), nullable=False)
    duration_semesters = db.Column(db.Integer, nullable=False, default=8)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)

    __table_args__ = (
        db.CheckConstraint("duration_semesters > 0", name="ck_program_semesters_pos"),
    )

    department = db.relationship("Department")
    student_groups = db.relationship("StudentGroup", back_populates="program")
    subjects = db.relationship("Subject", back_populates="program")

    def __repr__(self) -> str:
        return f"<Program {self.program_code}>"
