from flask_wtf import FlaskForm
from wtforms import (
    BooleanField,
    DateField,
    IntegerField,
    SelectField,
    StringField,
    SubmitField,
    TimeField,
)
from wtforms.validators import DataRequired, Length, NumberRange

from app.models.subject import SUBJECT_SESSION_TYPES


class AcademicYearForm(FlaskForm):
    year_label = StringField("Year Label (e.g. 2026-27)", validators=[DataRequired(), Length(max=32)])
    start_date = DateField("Start Date", validators=[DataRequired()])
    end_date = DateField("End Date", validators=[DataRequired()])
    is_current = BooleanField("Set as Current Academic Year")
    is_active = BooleanField("Active", default=True)
    submit = SubmitField("Save Academic Year")


class AcademicTermForm(FlaskForm):
    academic_year_id = SelectField("Academic Year", coerce=int, validators=[DataRequired()])
    term_code = StringField("Term Code (e.g. ODD-2026)", validators=[DataRequired(), Length(max=32)])
    term_name = StringField("Term Name", validators=[DataRequired(), Length(max=80)])
    start_date = DateField("Start Date", validators=[DataRequired()])
    end_date = DateField("End Date", validators=[DataRequired()])
    is_current = BooleanField("Set as Current Term")
    is_active = BooleanField("Active", default=True)
    submit = SubmitField("Save Academic Term")


class ProgramForm(FlaskForm):
    department_id = SelectField("Department", coerce=int, validators=[DataRequired()])
    program_code = StringField("Program Code", validators=[DataRequired(), Length(max=32)])
    program_name = StringField("Program Name", validators=[DataRequired(), Length(max=140)])
    duration_semesters = IntegerField("Duration (Semesters)", default=8, validators=[DataRequired(), NumberRange(min=1, max=16)])
    is_active = BooleanField("Active", default=True)
    submit = SubmitField("Save Program")


class StudentGroupForm(FlaskForm):
    program_id = SelectField("Program", coerce=int, validators=[DataRequired()])
    academic_year_id = SelectField("Academic Year", coerce=int, validators=[DataRequired()])
    group_code = StringField("Group Code (e.g. CSE-S5-A)", validators=[DataRequired(), Length(max=48)])
    semester_number = IntegerField("Semester", default=1, validators=[DataRequired(), NumberRange(min=1, max=16)])
    division = StringField("Division (e.g. A)", validators=[DataRequired(), Length(max=16)])
    expected_strength = IntegerField("Expected Strength", default=60, validators=[DataRequired(), NumberRange(min=1, max=500)])
    is_active = BooleanField("Active", default=True)
    submit = SubmitField("Save Student Group")


class SubjectForm(FlaskForm):
    department_id = SelectField("Department", coerce=int, validators=[DataRequired()])
    program_id = SelectField("Program", coerce=int, validators=[DataRequired()])
    subject_code = StringField("Subject Code", validators=[DataRequired(), Length(max=32)])
    subject_name = StringField("Subject Name", validators=[DataRequired(), Length(max=160)])
    semester_number = IntegerField("Semester", default=1, validators=[DataRequired(), NumberRange(min=1, max=16)])
    credits = IntegerField("Credits", default=3, validators=[DataRequired(), NumberRange(min=1, max=20)])
    session_type = SelectField(
        "Session Type",
        choices=[(t, t) for t in SUBJECT_SESSION_TYPES],
        validators=[DataRequired()],
    )
    is_active = BooleanField("Active", default=True)
    submit = SubmitField("Save Subject")


class WorkingDayForm(FlaskForm):
    is_working_day = BooleanField("Working Day")
    day_start_time = TimeField("Day Start Time", validators=[DataRequired()])
    day_end_time = TimeField("Day End Time", validators=[DataRequired()])
    submit = SubmitField("Update")
