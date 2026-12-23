from app.extensions import db


class RequestEquipment(db.Model):
    __tablename__ = "request_equipment"

    id = db.Column(db.Integer, primary_key=True)
    request_id = db.Column(db.Integer, db.ForeignKey("allocation_requests.id"), nullable=False)
    equipment_id = db.Column(db.Integer, db.ForeignKey("equipment.id"), nullable=False)
    quantity = db.Column(db.Integer, nullable=False, default=1)

    __table_args__ = (
        db.UniqueConstraint("request_id", "equipment_id", name="uq_request_equipment"),
        db.CheckConstraint("quantity > 0", name="ck_request_equipment_qty_pos"),
    )

    request = db.relationship("AllocationRequest", back_populates="equipment_requirements")
    equipment = db.relationship("Equipment")
