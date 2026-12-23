from app.extensions import db
from app.models.user import utcnow

FACILITY_TYPES = (
    "Lecture Hall",
    "Classroom",
    "Computer Lab",
    "Science Lab",
    "Seminar Room",
    "Auditorium",
    "Conference Room",
    "Workshop",
)

OPERATIONAL_STATUSES = (
    "Operational",
    "Under Maintenance",
    "Out of Service",
)


class Facility(db.Model):
    __tablename__ = "facilities"

    id = db.Column(db.Integer, primary_key=True)
    facility_code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    facility_name = db.Column(db.String(140), nullable=False, index=True)
    facility_type = db.Column(db.String(64), nullable=False, index=True)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=False)
    building_name = db.Column(db.String(100), nullable=False, index=True)
    floor_number = db.Column(db.Integer, nullable=False, default=0)
    capacity = db.Column(db.Integer, nullable=False)
    is_accessible = db.Column(db.Boolean, nullable=False, default=True)
    operational_status = db.Column(db.String(32), nullable=False, default="Operational")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    notes = db.Column(db.Text, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        db.CheckConstraint("capacity > 0", name="ck_facilities_capacity_positive"),
    )

    department = db.relationship("Department", back_populates="facilities")
    equipment_assignments = db.relationship(
        "FacilityEquipment", back_populates="facility", cascade="all, delete-orphan"
    )
    maintenance_records = db.relationship(
        "MaintenanceRecord", back_populates="facility", lazy="dynamic"
    )

    def __repr__(self) -> str:
        return f"<Facility {self.facility_code} - {self.facility_name}>"
