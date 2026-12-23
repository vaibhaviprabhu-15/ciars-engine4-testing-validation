from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DateField,
    FloatField,
    IntegerField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
    TimeField,
)
from wtforms.validators import DataRequired, Length, NumberRange, Optional

from app.models.facility import FACILITY_TYPES
from app.services.allocation import RANKING_PROFILE_LABELS


class AvailabilitySearchForm(FlaskForm):
    event_date = DateField("Date", validators=[DataRequired()])
    start_time = TimeField("Start Time", validators=[DataRequired()])
    end_time = TimeField("End Time", validators=[DataRequired()])
    expected_attendees = IntegerField("Expected Attendees", validators=[DataRequired(), NumberRange(min=1, max=5000)])
    facility_type = SelectField(
        "Facility Type",
        choices=[("", "Any Type")] + [(t, t) for t in FACILITY_TYPES],
        validators=[Optional()],
    )
    department_id = SelectField("Department", coerce=int, validators=[Optional()])
    preferred_building = StringField("Preferred Building", validators=[Optional(), Length(max=100)])
    require_accessible = BooleanField("Require Accessible Room", default=False)
    ranking_profile = SelectField(
        "Ranking Priority",
        choices=[(k, v) for k, v in RANKING_PROFILE_LABELS.items()],
        default="balanced",
    )
    weight_equipment = FloatField("Equipment Weight", default=50.0, validators=[Optional(), NumberRange(min=0, max=100)])
    weight_capacity = FloatField("Capacity Fit Weight", default=30.0, validators=[Optional(), NumberRange(min=0, max=100)])
    weight_building = FloatField("Building Weight", default=20.0, validators=[Optional(), NumberRange(min=0, max=100)])
    weight_accessibility = FloatField("Accessibility Weight", default=0.0, validators=[Optional(), NumberRange(min=0, max=100)])
    extended_signals = BooleanField("Enable Smart Multi-Factor Signals", default=False)
    sort_by = SelectField(
        "Sort By",
        choices=[
            ("score", "Relevance Score (High to Low)"),
            ("capacity_asc", "Capacity (Smallest Eligible First)"),
            ("name", "Facility Name (A–Z)"),
        ],
        default="score",
    )
    submit = SubmitField("Search & Rank Facilities")


class AllocationRequestForm(FlaskForm):
    department_id = SelectField("Department", coerce=int, validators=[DataRequired()])
    facility_type = SelectField(
        "Facility Type",
        choices=[(t, t) for t in FACILITY_TYPES],
        validators=[DataRequired()],
    )
    requested_facility_id = SelectField("Requested Facility", coerce=int, validators=[Optional()])
    purpose = StringField("Purpose / Event Title", validators=[DataRequired(), Length(max=255)])
    event_date = DateField("Date", validators=[DataRequired()])
    start_time = TimeField("Start Time", validators=[DataRequired()])
    end_time = TimeField("End Time", validators=[DataRequired()])
    expected_attendees = IntegerField("Expected Attendees", validators=[DataRequired(), NumberRange(min=1, max=5000)])
    preferred_building = StringField("Preferred Building", validators=[Optional(), Length(max=100)])
    require_accessible = BooleanField("Require Accessible Room", default=False)
    ranking_profile = SelectField(
        "Ranking Profile",
        choices=[(k, v) for k, v in RANKING_PROFILE_LABELS.items() if k != "custom"],
        default="balanced",
    )
    remarks = TextAreaField("Remarks", validators=[Optional(), Length(max=1000)])
    submit = SubmitField("Submit Request")


class DecisionNotesForm(FlaskForm):
    notes = TextAreaField("Decision Notes", validators=[Optional(), Length(max=1000)])
    submit = SubmitField("Submit")
