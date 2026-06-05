from flask_wtf import FlaskForm
from flask_wtf.file import FileAllowed, FileField
from wtforms import (
    BooleanField,
    DateTimeLocalField,
    IntegerField,
    PasswordField,
    SelectField,
    StringField,
    SubmitField,
    TextAreaField,
)
from wtforms.validators import DataRequired, Email, Length, NumberRange, Optional


class LoginForm(FlaskForm):
    username = StringField("Логин", validators=[DataRequired()])
    password = PasswordField("Пароль", validators=[DataRequired()])
    remember = BooleanField("Запомнить меня")
    submit = SubmitField("Войти")


class UserForm(FlaskForm):
    username = StringField("Логин", validators=[DataRequired(), Length(max=80)])
    email = StringField("Email", validators=[DataRequired(), Email(), Length(max=120)])
    full_name = StringField("ФИО", validators=[DataRequired(), Length(max=120)])
    password = PasswordField("Пароль", validators=[Optional(), Length(min=6)])
    role_id = SelectField("Роль", coerce=int, validators=[DataRequired()])
    submit = SubmitField("Сохранить")


class CourseForm(FlaskForm):
    title = StringField("Название", validators=[DataRequired(), Length(max=160)])
    description = TextAreaField("Описание", validators=[DataRequired()])
    teacher_id = SelectField("Преподаватель", coerce=int, validators=[Optional()])
    submit = SubmitField("Сохранить")


class EnrollmentForm(FlaskForm):
    student_id = SelectField("Студент", coerce=int, validators=[DataRequired()])
    course_id = SelectField("Курс", coerce=int, validators=[DataRequired()])
    submit = SubmitField("Подключить")


class AssignmentForm(FlaskForm):
    title = StringField("Название", validators=[DataRequired(), Length(max=160)])
    description = TextAreaField("Описание", validators=[DataRequired()])
    material = FileField(
        "Учебный материал",
        validators=[
            FileAllowed(
                ["pdf", "doc", "docx", "ppt", "pptx", "txt", "zip", "png", "jpg", "jpeg"],
                "Разрешены PDF, DOC/DOCX, PPT/PPTX, TXT, ZIP и изображения.",
            )
        ],
    )
    due_date = DateTimeLocalField("Срок сдачи", format="%Y-%m-%dT%H:%M", validators=[Optional()])
    submit = SubmitField("Сохранить")


class GradeForm(FlaskForm):
    score = IntegerField("Оценка", validators=[DataRequired(), NumberRange(min=0, max=100)])
    feedback = TextAreaField("Обратная связь", validators=[Optional()])
    submit = SubmitField("Сохранить оценку")


class SubmissionForm(FlaskForm):
    answer_text = TextAreaField("Ответ", validators=[DataRequired()])
    submit = SubmitField("Отправить")
