from app.extensions import db
from app.models.user import utcnow

EQUIPMENT_CATEGORIES = (
    "Audio/Visual",
    "Computing",
    "Networking",
    "Laboratory",
    "Furniture",
    "Power/Backup",
    "Other",
)

EQUIPMENT_CONDITIONS = (
    "Good",
    "Fair",
    "Needs Repair",
    "Out of Service",
)


class Equipment(db.Model):
    __tablename__ = "equipment"

    id = db.Column(db.Integer, primary_key=True)
    equipment_code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    equipment_name = db.Column(db.String(140), nullable=False, index=True)
    category = db.Column(db.String(64), nullable=False, index=True)
    total_quantity = db.Column(db.Integer, nullable=False, default=1)
    condition_status = db.Column(db.String(32), nullable=False, default="Good")
    description = db.Column(db.Text, nullable=True)
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        db.CheckConstraint("total_quantity >= 0", name="ck_equipment_qty_nonneg"),
    )

    facility_assignments = db.relationship(
        "FacilityEquipment", back_populates="equipment", cascade="all, delete-orphan"
    )
    maintenance_records = db.relationship(
        "MaintenanceRecord", back_populates="equipment", lazy="dynamic"
    )

    @property
    def assigned_quantity(self) -> int:
        return sum(a.quantity for a in self.facility_assignments)

    @property
    def unassigned_quantity(self) -> int:
        return max(0, self.total_quantity - self.assigned_quantity)

    def __repr__(self) -> str:
        return f"<Equipment {self.equipment_code} - {self.equipment_name}>"
