from flask_wtf import FlaskForm
from wtforms import (
    DateField,
    HiddenField,
    SelectField,
    SelectMultipleField,
    StringField,
    SubmitField,
    TimeField,
)
from wtforms.validators import DataRequired, Length, Optional

from app.models.subject import SUBJECT_SESSION_TYPES
from app.models.timetable import DAY_NAMES, EXCEPTION_TYPES


class TimetableEntryForm(FlaskForm):
    academic_term_id = SelectField("Academic Term", coerce=int, validators=[DataRequired()])
    program_id = SelectField("Program", coerce=int, validators=[DataRequired()])
    student_group_id = SelectField("Student Group / Division", coerce=int, validators=[DataRequired()])
    subject_id = SelectField("Subject", coerce=int, validators=[DataRequired()])
    facility_id = SelectField("Facility", coerce=int, validators=[DataRequired()])
    day_of_week = SelectField(
        "Day of Week",
        coerce=int,
        choices=[(d, name) for d, name in DAY_NAMES[:6]],
        validators=[DataRequired()],
    )
    start_time = TimeField("Start Time", validators=[DataRequired()])
    end_time = TimeField("End Time", validators=[DataRequired()])
    effective_start_date = DateField("Effective Start Date", validators=[DataRequired()])
    effective_end_date = DateField("Effective End Date", validators=[DataRequired()])
    faculty_user_ids = SelectMultipleField("Faculty Member(s)", coerce=int, validators=[DataRequired()])
    session_kind = SelectField(
        "Session Type",
        choices=[(t, t) for t in SUBJECT_SESSION_TYPES],
        default="Lecture",
    )
    notes = StringField("Notes", validators=[Optional(), Length(max=255)])
    version = HiddenField(default="1")
    submit = SubmitField("Save Timetable Entry")


class TimetableExceptionForm(FlaskForm):
    academic_term_id = SelectField("Academic Term", coerce=int, validators=[DataRequired()])
    student_group_id = SelectField("Student Group", coerce=int, validators=[DataRequired()])
    subject_id = SelectField("Subject", coerce=int, validators=[DataRequired()])
    exception_type = SelectField(
        "Exception Type",
        choices=[(t, t) for t in EXCEPTION_TYPES],
        validators=[DataRequired()],
    )
    exception_date = DateField("Exception Date", validators=[DataRequired()])
    replacement_date = DateField("Moved / Replacement Date (Optional)", validators=[Optional()])
    facility_id = SelectField("Override / Target Facility", coerce=int, validators=[Optional()])
    start_time = TimeField("Override / Target Start Time", validators=[Optional()])
    end_time = TimeField("Override / Target End Time", validators=[Optional()])
    faculty_user_id = SelectField("Override / Target Faculty", coerce=int, validators=[Optional()])
    reason = StringField("Reason", validators=[DataRequired(), Length(max=255)])
    submit = SubmitField("Save Exception")
