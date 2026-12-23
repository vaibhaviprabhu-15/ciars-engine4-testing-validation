from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DecimalField,
    IntegerField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Length, NumberRange, Optional

from app.models.equipment import EQUIPMENT_CATEGORIES, EQUIPMENT_CONDITIONS
from app.models.facility import FACILITY_TYPES, OPERATIONAL_STATUSES
from app.models.maintenance import MAINTENANCE_PRIORITIES, MAINTENANCE_STATUSES


class DepartmentForm(FlaskForm):
    code = StringField("Department Code", validators=[DataRequired(), Length(max=24)])
    name = StringField("Department Name", validators=[DataRequired(), Length(max=140)])
    description = TextAreaField("Description", validators=[Optional(), Length(max=500)])
    submit = SubmitField("Save Department")


class FacilityForm(FlaskForm):
    facility_code = StringField("Facility Code", validators=[DataRequired(), Length(max=32)])
    facility_name = StringField("Facility Name", validators=[DataRequired(), Length(max=140)])
    facility_type = SelectField(
        "Facility Type",
        choices=[(t, t) for t in FACILITY_TYPES],
        validators=[DataRequired()],
    )
    department_id = SelectField("Department", coerce=int, validators=[DataRequired()])
    building_name = StringField("Building Name", validators=[DataRequired(), Length(max=100)])
    floor_number = IntegerField("Floor Number", default=0, validators=[NumberRange(min=-2, max=50)])
    capacity = IntegerField("Capacity", validators=[DataRequired(), NumberRange(min=1, max=5000)])
    is_accessible = BooleanField("Wheelchair / Step-Free Accessible", default=True)
    operational_status = SelectField(
        "Operational Status",
        choices=[(s, s) for s in OPERATIONAL_STATUSES],
        validators=[DataRequired()],
    )
    notes = TextAreaField("Notes", validators=[Optional(), Length(max=1000)])
    submit = SubmitField("Save Facility")


class EquipmentForm(FlaskForm):
    equipment_code = StringField("Equipment Code", validators=[DataRequired(), Length(max=32)])
    equipment_name = StringField("Equipment Name", validators=[DataRequired(), Length(max=140)])
    category = SelectField(
        "Category",
        choices=[(c, c) for c in EQUIPMENT_CATEGORIES],
        validators=[DataRequired()],
    )
    total_quantity = IntegerField("Total Quantity", validators=[NumberRange(min=0, max=10000)])
    condition_status = SelectField(
        "Condition Status",
        choices=[(s, s) for s in EQUIPMENT_CONDITIONS],
        validators=[DataRequired()],
    )
    description = TextAreaField("Description", validators=[Optional(), Length(max=1000)])
    is_active = BooleanField("Active", default=True)
    submit = SubmitField("Save Equipment")


class FacilityEquipmentAssignForm(FlaskForm):
    equipment_id = SelectField("Equipment", coerce=int, validators=[DataRequired()])
    quantity = IntegerField("Quantity", validators=[DataRequired(), NumberRange(min=1, max=1000)])
    notes = StringField("Notes", validators=[Optional(), Length(max=255)])
    submit = SubmitField("Assign Equipment")


class MaintenanceReportForm(FlaskForm):
    facility_id = SelectField("Facility (Optional)", coerce=int, validators=[Optional()])
    equipment_id = SelectField("Equipment (Optional)", coerce=int, validators=[Optional()])
    title = StringField("Issue Title", validators=[DataRequired(), Length(max=160)])
    description = TextAreaField("Issue Description", validators=[DataRequired(), Length(max=2000)])
    priority = SelectField(
        "Priority",
        choices=[(p, p) for p in MAINTENANCE_PRIORITIES],
        default="Medium",
        validators=[DataRequired()],
    )
    estimated_cost = DecimalField("Estimated Cost", places=2, validators=[Optional(), NumberRange(min=0)])
    vendor = StringField("Vendor / Contractor", validators=[Optional(), Length(max=140)])
    submit = SubmitField("Report Issue")


class MaintenanceUpdateForm(FlaskForm):
    status = SelectField(
        "Status",
        choices=[(s, s) for s in MAINTENANCE_STATUSES],
        validators=[DataRequired()],
    )
    resolution_details = TextAreaField("Resolution Details", validators=[Optional(), Length(max=2000)])
    estimated_cost = DecimalField("Estimated Cost", places=2, validators=[Optional(), NumberRange(min=0)])
    actual_cost = DecimalField("Actual Cost", places=2, validators=[Optional(), NumberRange(min=0)])
    vendor = StringField("Vendor / Contractor", validators=[Optional(), Length(max=140)])
    submit = SubmitField("Update Maintenance Ticket")
