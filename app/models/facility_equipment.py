from app.extensions import db
from app.models.user import utcnow


class FacilityEquipment(db.Model):
    __tablename__ = "facility_equipment"

    id = db.Column(db.Integer, primary_key=True)
    facility_id = db.Column(db.Integer, db.ForeignKey("facilities.id"), nullable=False)
    equipment_id = db.Column(db.Integer, db.ForeignKey("equipment.id"), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)
    notes = db.Column(db.String(255), nullable=True)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        db.UniqueConstraint("facility_id", "equipment_id", name="uq_facility_equipment"),
        db.CheckConstraint("quantity > 0", name="ck_facility_equipment_qty_positive"),
    )

    facility = db.relationship("Facility", back_populates="equipment_assignments")
    equipment = db.relationship("Equipment", back_populates="facility_assignments")
