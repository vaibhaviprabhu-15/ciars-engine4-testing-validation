from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DateField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
    TimeField,
)
from wtforms.validators import DataRequired, Email, Length, NumberRange, Optional

from app.models.facility import FACILITY_TYPES


class FacultyCreateForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(max=120)])
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=160)])
    password = PasswordField("Initial Password", validators=[DataRequired(), Length(min=8, max=128)])
    employee_code = StringField("Employee Code", validators=[DataRequired(), Length(max=32)])
    department_id = SelectField("Department", coerce=int, validators=[DataRequired()])
    designation = StringField("Designation", default="Assistant Professor", validators=[DataRequired(), Length(max=100)])
    phone = StringField("Phone", validators=[Optional(), Length(max=32)])
    office_room = StringField("Office Room", validators=[Optional(), Length(max=64)])
    specialization = StringField("Specialization", validators=[Optional(), Length(max=160)])
    submit = SubmitField("Create Faculty Account")


class FacultyEditForm(FlaskForm):
    full_name = StringField("Full Name", validators=[DataRequired(), Length(max=120)])
    employee_code = StringField("Employee Code", validators=[DataRequired(), Length(max=32)])
    department_id = SelectField("Department", coerce=int, validators=[DataRequired()])
    designation = StringField("Designation", validators=[DataRequired(), Length(max=100)])
    phone = StringField("Phone", validators=[Optional(), Length(max=32)])
    office_room = StringField("Office Room", validators=[Optional(), Length(max=64)])
    specialization = StringField("Specialization", validators=[Optional(), Length(max=160)])
    submit = SubmitField("Update Faculty Profile")


class FacultySpaceRequestForm(FlaskForm):
    facility_type = SelectField(
        "Facility Type",
        choices=[(t, t) for t in FACILITY_TYPES],
        validators=[DataRequired()],
    )
    requested_facility_id = SelectField("Preferred Facility", coerce=int, validators=[DataRequired()])
    purpose = StringField("Session / Event Purpose", validators=[DataRequired(), Length(max=255)])
    event_date = DateField("Date", validators=[DataRequired()])
    start_time = TimeField("Start Time", validators=[DataRequired()])
    end_time = TimeField("End Time", validators=[DataRequired()])
    expected_attendees = IntegerField("Expected Attendees", validators=[DataRequired(), NumberRange(min=1, max=5000)])
    preferred_building = StringField("Preferred Building", validators=[Optional(), Length(max=100)])
    require_accessible = BooleanField("Require Accessible Room", default=False)
    remarks = TextAreaField("Remarks", validators=[Optional(), Length(max=1000)])
    submit = SubmitField("Submit Space Request")


class FacultyEquipmentRequestForm(FlaskForm):
    requested_facility_id = SelectField("Target Facility", coerce=int, validators=[DataRequired()])
    purpose = StringField("Equipment Request Purpose", validators=[DataRequired(), Length(max=255)])
    event_date = DateField("Date", validators=[DataRequired()])
    start_time = TimeField("Start Time", validators=[DataRequired()])
    end_time = TimeField("End Time", validators=[DataRequired()])
    expected_attendees = IntegerField("Expected Attendees", default=30, validators=[DataRequired(), NumberRange(min=1, max=5000)])
    remarks = TextAreaField("Remarks", validators=[Optional(), Length(max=1000)])
    submit = SubmitField("Submit Equipment Request")
