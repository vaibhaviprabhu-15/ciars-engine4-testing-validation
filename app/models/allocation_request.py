from app.extensions import db
from app.models.user import utcnow

REQUEST_STATUSES = ("Pending", "Approved", "Confirmed", "Rejected", "Cancelled")
REQUEST_KINDS = ("Space", "Equipment")
RANKING_PROFILES = (
    "balanced",
    "capacity_fit",
    "building_first",
    "equipment_first",
    "accessibility_first",
    "custom",
)


class AllocationRequest(db.Model):
    __tablename__ = "allocation_requests"

    id = db.Column(db.Integer, primary_key=True)
    reference_code = db.Column(db.String(32), unique=True, nullable=False, index=True)
    requester_id = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False, index=True)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=False)
    requested_facility_id = db.Column(db.Integer, db.ForeignKey("facilities.id"), nullable=True)
    selected_facility_id = db.Column(db.Integer, db.ForeignKey("facilities.id"), nullable=True)
    facility_type = db.Column(db.String(64), nullable=False)
    request_kind = db.Column(db.String(24), nullable=False, default="Space")
    purpose = db.Column(db.String(255), nullable=False)
    event_date = db.Column(db.Date, nullable=False, index=True)
    start_time = db.Column(db.Time, nullable=False)
    end_time = db.Column(db.Time, nullable=False)
    expected_attendees = db.Column(db.Integer, nullable=False)
    preferred_building = db.Column(db.String(100), nullable=True)
    require_accessible = db.Column(db.Boolean, nullable=False, default=False)
    ranking_profile = db.Column(db.String(32), nullable=False, default="balanced")
    remarks = db.Column(db.Text, nullable=True)
    status = db.Column(db.String(24), nullable=False, default="Pending", index=True)
    created_at = db.Column(db.DateTime, nullable=False, default=utcnow)
    updated_at = db.Column(db.DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    __table_args__ = (
        db.CheckConstraint("expected_attendees > 0", name="ck_alloc_req_attendees_pos"),
        db.CheckConstraint("end_time > start_time", name="ck_alloc_req_time_order"),
    )

    requester = db.relationship("User", foreign_keys=[requester_id])
    department = db.relationship("Department")
    requested_facility = db.relationship("Facility", foreign_keys=[requested_facility_id])
    selected_facility = db.relationship("Facility", foreign_keys=[selected_facility_id])
    equipment_requirements = db.relationship(
        "RequestEquipment", back_populates="request", cascade="all, delete-orphan"
    )
    allocations = db.relationship(
        "Allocation", back_populates="request", cascade="all, delete-orphan", order_by="Allocation.id.desc()"
    )
    decisions = db.relationship(
        "AllocationDecision", back_populates="request", cascade="all, delete-orphan", order_by="AllocationDecision.created_at.asc(), AllocationDecision.id.asc()"
    )

    @property
    def active_allocation(self):
        for alloc in self.allocations:
            if alloc.status in ("Approved", "Confirmed"):
                return alloc
        return None

    @property
    def target_facility_id(self):
        return self.selected_facility_id or self.requested_facility_id
