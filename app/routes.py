import os
from uuid import uuid4

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, send_from_directory, url_for
from flask_login import current_user, login_user, logout_user
from werkzeug.utils import secure_filename

from app.decorators import roles_required
from app.extensions import db
from app.form_defs import (
    AssignmentForm,
    CourseForm,
    EnrollmentForm,
    GradeForm,
    LoginForm,
    SubmissionForm,
    UserForm,
)
from app.domain import Assignment, Course, Enrollment, Grade, Role, Submission, User


main_bp = Blueprint("main", __name__)
auth_bp = Blueprint("auth", __name__)
admin_bp = Blueprint("admin", __name__)
teacher_bp = Blueprint("teacher", __name__)
student_bp = Blueprint("student", __name__)


def save_assignment_material(file_storage):
    if not file_storage or not file_storage.filename:
        return None, None

    original_filename = file_storage.filename
    safe_name = secure_filename(original_filename)
    if not safe_name:
        safe_name = "material"
    filename = f"{uuid4().hex}_{safe_name}"
    file_storage.save(os.path.join(current_app.config["UPLOAD_FOLDER"], filename))
    return filename, original_filename


def delete_assignment_material(assignment):
    if not assignment.material_filename:
        return
    path = os.path.join(current_app.config["UPLOAD_FOLDER"], assignment.material_filename)
    if os.path.exists(path):
        os.remove(path)


def can_access_assignment_material(assignment):
    if current_user.has_role("admin"):
        return True
    if current_user.has_role("teacher"):
        return assignment.course.teacher_id == current_user.id
    if current_user.has_role("student"):
        return Enrollment.query.filter_by(student_id=current_user.id, course_id=assignment.course_id).first() is not None
    return False


def build_course_grade_stats(student_id, course=None):
    query = Submission.query.filter_by(student_id=student_id)
    if course is not None:
        assignment_ids = [assignment.id for assignment in course.assignments]
        if not assignment_ids:
            return {"graded": 0, "pending": 0, "average": None, "max": None, "min": None, "total": 0}
        query = query.filter(Submission.assignment_id.in_(assignment_ids))

    stats_by_course = {}
    for submission in query.all():
        course_obj = submission.assignment.course
        stats = stats_by_course.setdefault(
            course_obj.id,
            {"course": course_obj, "graded": 0, "pending": 0, "scores": [], "total": 0},
        )
        stats["total"] += 1
        if submission.grade:
            stats["graded"] += 1
            stats["scores"].append(submission.grade.score)
        else:
            stats["pending"] += 1

    if course is not None:
        stats = stats_by_course.get(course.id, {"graded": 0, "pending": 0, "scores": [], "total": 0})
        scores = stats["scores"]
        return {
            "graded": stats["graded"],
            "pending": stats["pending"],
            "average": round(sum(scores) / len(scores), 1) if scores else None,
            "max": max(scores) if scores else None,
            "min": min(scores) if scores else None,
            "total": stats["total"],
        }

    result = []
    for stats in stats_by_course.values():
        scores = stats["scores"]
        result.append(
            {
                "course": stats["course"],
                "graded": stats["graded"],
                "pending": stats["pending"],
                "average": round(sum(scores) / len(scores), 1) if scores else None,
                "max": max(scores) if scores else None,
                "min": min(scores) if scores else None,
                "total": stats["total"],
            }
        )
    return sorted(result, key=lambda item: item["course"].title)


@main_bp.route("/")
def index():
    if current_user.is_authenticated:
        if current_user.has_role("admin"):
            return redirect(url_for("admin.dashboard"))
        if current_user.has_role("teacher"):
            return redirect(url_for("teacher.teacher_dashboard"))
        return redirect(url_for("student.student_dashboard"))
    return render_template("main/index.html")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("main.index"))
    form = LoginForm()
    if form.validate_on_submit():
        user = User.query.filter_by(username=form.username.data.strip()).first()
        if user and user.check_password(form.password.data):
            login_user(user, remember=form.remember.data)
            flash("Вы успешно вошли в систему.", "success")
            return redirect(request.args.get("next") or url_for("main.index"))
        flash("Неверный логин или пароль.", "danger")
    return render_template("auth/login.html", form=form)


@auth_bp.route("/logout")
def logout():
    logout_user()
    flash("Вы вышли из системы.", "info")
    return redirect(url_for("auth.login"))


def populate_user_form(form):
    form.role_id.choices = [(role.id, role.description) for role in Role.query.order_by(Role.id)]


def populate_course_form(form):
    teachers = User.query.join(Role).filter(Role.name == "teacher").order_by(User.full_name)
    form.teacher_id.choices = [(0, "Без преподавателя")] + [(teacher.id, teacher.full_name) for teacher in teachers]


def populate_enrollment_form(form):
    students = User.query.join(Role).filter(Role.name == "student").order_by(User.full_name)
    courses = Course.query.order_by(Course.title)
    form.student_id.choices = [(student.id, student.full_name) for student in students]
    form.course_id.choices = [(course.id, course.title) for course in courses]


@admin_bp.route("/")
@roles_required("admin")
def dashboard():
    stats = {"users": User.query.count(), "courses": Course.query.count(), "enrollments": Enrollment.query.count()}
    return render_template("admin/dashboard.html", stats=stats)


@admin_bp.route("/users")
@roles_required("admin")
def users():
    return render_template("admin/users.html", users=User.query.join(Role).order_by(Role.id, User.full_name).all())


@admin_bp.route("/users/create", methods=["GET", "POST"])
@roles_required("admin")
def create_user():
    form = UserForm()
    populate_user_form(form)
    if form.validate_on_submit():
        if not form.password.data:
            flash("Пароль обязателен для нового пользователя.", "danger")
        elif User.query.filter_by(username=form.username.data.strip()).first():
            flash("Пользователь с таким логином уже существует.", "danger")
        elif User.query.filter_by(email=form.email.data.strip()).first():
            flash("Пользователь с таким email уже существует.", "danger")
        else:
            user = User(
                username=form.username.data.strip(),
                email=form.email.data.strip(),
                full_name=form.full_name.data.strip(),
                role_id=form.role_id.data,
            )
            user.set_password(form.password.data)
            db.session.add(user)
            db.session.commit()
            flash("Пользователь создан.", "success")
            return redirect(url_for("admin.users"))
    return render_template("admin/user_form.html", form=form, title="Новый пользователь")


@admin_bp.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@roles_required("admin")
def edit_user(user_id):
    user = User.query.get_or_404(user_id)
    form = UserForm(obj=user)
    populate_user_form(form)
    if form.validate_on_submit():
        duplicate_username = User.query.filter(User.username == form.username.data.strip(), User.id != user.id).first()
        duplicate_email = User.query.filter(User.email == form.email.data.strip(), User.id != user.id).first()
        if duplicate_username:
            flash("Пользователь с таким логином уже существует.", "danger")
        elif duplicate_email:
            flash("Пользователь с таким email уже существует.", "danger")
        else:
            user.username = form.username.data.strip()
            user.email = form.email.data.strip()
            user.full_name = form.full_name.data.strip()
            user.role_id = form.role_id.data
            if form.password.data:
                user.set_password(form.password.data)
            db.session.commit()
            flash("Пользователь обновлен.", "success")
            return redirect(url_for("admin.users"))
    return render_template("admin/user_form.html", form=form, title="Редактировать пользователя")


@admin_bp.route("/users/<int:user_id>/delete", methods=["POST"])
@roles_required("admin")
def delete_user(user_id):
    db.session.delete(User.query.get_or_404(user_id))
    db.session.commit()
    flash("Пользователь удален.", "info")
    return redirect(url_for("admin.users"))


@admin_bp.route("/courses")
@roles_required("admin")
def courses():
    return render_template("admin/courses.html", courses=Course.query.order_by(Course.title).all())


@admin_bp.route("/courses/create", methods=["GET", "POST"])
@roles_required("admin")
def create_course():
    form = CourseForm()
    populate_course_form(form)
    if form.validate_on_submit():
        db.session.add(Course(title=form.title.data.strip(), description=form.description.data.strip(), teacher_id=form.teacher_id.data or None))
        db.session.commit()
        flash("Курс создан.", "success")
        return redirect(url_for("admin.courses"))
    return render_template("admin/course_form.html", form=form, title="Новый курс")


@admin_bp.route("/courses/<int:course_id>/edit", methods=["GET", "POST"])
@roles_required("admin")
def edit_course(course_id):
    course = Course.query.get_or_404(course_id)
    form = CourseForm(obj=course)
    populate_course_form(form)
    if request.method == "GET":
        form.teacher_id.data = course.teacher_id or 0
    if form.validate_on_submit():
        course.title = form.title.data.strip()
        course.description = form.description.data.strip()
        course.teacher_id = form.teacher_id.data or None
        db.session.commit()
        flash("Курс обновлен.", "success")
        return redirect(url_for("admin.courses"))
    return render_template("admin/course_form.html", form=form, title="Редактировать курс")


@admin_bp.route("/courses/<int:course_id>/delete", methods=["POST"])
@roles_required("admin")
def delete_course(course_id):
    db.session.delete(Course.query.get_or_404(course_id))
    db.session.commit()
    flash("Курс удален.", "info")
    return redirect(url_for("admin.courses"))


@admin_bp.route("/enrollments", methods=["GET", "POST"])
@roles_required("admin")
def enrollments():
    form = EnrollmentForm()
    populate_enrollment_form(form)
    if form.validate_on_submit():
        exists = Enrollment.query.filter_by(student_id=form.student_id.data, course_id=form.course_id.data).first()
        if exists:
            flash("Студент уже подключен к этому курсу.", "warning")
        else:
            db.session.add(Enrollment(student_id=form.student_id.data, course_id=form.course_id.data))
            db.session.commit()
            flash("Студент подключен к курсу.", "success")
            return redirect(url_for("admin.enrollments"))
    return render_template("admin/enrollments.html", form=form, enrollments=Enrollment.query.order_by(Enrollment.enrolled_at.desc()).all())


@admin_bp.route("/enrollments/<int:enrollment_id>/delete", methods=["POST"])
@roles_required("admin")
def delete_enrollment(enrollment_id):
    db.session.delete(Enrollment.query.get_or_404(enrollment_id))
    db.session.commit()
    flash("Подключение удалено.", "info")
    return redirect(url_for("admin.enrollments"))


def teacher_course_or_404(course_id):
    course = Course.query.get_or_404(course_id)
    if course.teacher_id != current_user.id:
        abort(403)
    return course


@teacher_bp.route("/")
@roles_required("teacher")
def teacher_dashboard():
    return render_template("teacher/dashboard.html", courses=Course.query.filter_by(teacher_id=current_user.id).order_by(Course.title).all())


@teacher_bp.route("/courses/<int:course_id>")
@roles_required("teacher")
def teacher_course_detail(course_id):
    return render_template("teacher/course_detail.html", course=teacher_course_or_404(course_id))


@teacher_bp.route("/courses/<int:course_id>/assignments/create", methods=["GET", "POST"])
@roles_required("teacher")
def create_assignment(course_id):
    course = teacher_course_or_404(course_id)
    form = AssignmentForm()
    if form.validate_on_submit():
        material_filename, material_original_filename = save_assignment_material(form.material.data)
        db.session.add(
            Assignment(
                course_id=course.id,
                title=form.title.data.strip(),
                description=form.description.data.strip(),
                material_filename=material_filename,
                material_original_filename=material_original_filename,
                due_date=form.due_date.data,
            )
        )
        db.session.commit()
        flash("Задание создано.", "success")
        return redirect(url_for("teacher.teacher_course_detail", course_id=course.id))
    return render_template("teacher/assignment_form.html", form=form, course=course, title="Новое задание", assignment=None)


@teacher_bp.route("/assignments/<int:assignment_id>/edit", methods=["GET", "POST"])
@roles_required("teacher")
def edit_assignment(assignment_id):
    assignment = Assignment.query.get_or_404(assignment_id)
    teacher_course_or_404(assignment.course_id)
    form = AssignmentForm(obj=assignment)
    if form.validate_on_submit():
        assignment.title = form.title.data.strip()
        assignment.description = form.description.data.strip()
        assignment.due_date = form.due_date.data
        material_filename, material_original_filename = save_assignment_material(form.material.data)
        if material_filename:
            delete_assignment_material(assignment)
            assignment.material_filename = material_filename
            assignment.material_original_filename = material_original_filename
        db.session.commit()
        flash("Задание обновлено.", "success")
        return redirect(url_for("teacher.teacher_course_detail", course_id=assignment.course_id))
    return render_template("teacher/assignment_form.html", form=form, course=assignment.course, title="Редактировать задание", assignment=assignment)


@teacher_bp.route("/assignments/<int:assignment_id>/delete", methods=["POST"])
@roles_required("teacher")
def delete_assignment(assignment_id):
    assignment = Assignment.query.get_or_404(assignment_id)
    course_id = assignment.course_id
    teacher_course_or_404(course_id)
    delete_assignment_material(assignment)
    db.session.delete(assignment)
    db.session.commit()
    flash("Задание удалено.", "info")
    return redirect(url_for("teacher.teacher_course_detail", course_id=course_id))


@teacher_bp.route("/assignments/<int:assignment_id>/submissions")
@roles_required("teacher")
def submissions(assignment_id):
    assignment = Assignment.query.get_or_404(assignment_id)
    teacher_course_or_404(assignment.course_id)
    return render_template("teacher/submissions.html", assignment=assignment)


@teacher_bp.route("/submissions/<int:submission_id>/grade", methods=["GET", "POST"])
@roles_required("teacher")
def grade_submission(submission_id):
    submission = Submission.query.get_or_404(submission_id)
    teacher_course_or_404(submission.assignment.course_id)
    form = GradeForm(obj=submission.grade)
    if form.validate_on_submit():
        grade = submission.grade or Grade(submission_id=submission.id)
        grade.score = form.score.data
        grade.feedback = form.feedback.data.strip() if form.feedback.data else ""
        db.session.add(grade)
        db.session.commit()
        flash("Оценка сохранена.", "success")
        return redirect(url_for("teacher.submissions", assignment_id=submission.assignment_id))
    return render_template("teacher/grade_form.html", form=form, submission=submission)


@teacher_bp.route("/assignments/<int:assignment_id>/material")
@roles_required("teacher", "student", "admin")
def download_assignment_material(assignment_id):
    assignment = Assignment.query.get_or_404(assignment_id)
    if not assignment.material_filename or not can_access_assignment_material(assignment):
        abort(404)
    return send_from_directory(
        current_app.config["UPLOAD_FOLDER"],
        assignment.material_filename,
        as_attachment=True,
        download_name=assignment.material_original_filename or assignment.material_filename,
    )


def enrolled_course_or_404(course_id):
    enrollment = Enrollment.query.filter_by(student_id=current_user.id, course_id=course_id).first()
    if not enrollment:
        abort(403)
    return enrollment.course


@student_bp.route("/")
@roles_required("student")
def student_dashboard():
    return render_template("student/dashboard.html", enrollments=Enrollment.query.filter_by(student_id=current_user.id).all())


@student_bp.route("/courses")
@roles_required("student")
def student_courses():
    enrolled_ids = {enrollment.course_id for enrollment in Enrollment.query.filter_by(student_id=current_user.id).all()}
    return render_template("student/courses.html", courses=Course.query.order_by(Course.title).all(), enrolled_ids=enrolled_ids)


@student_bp.route("/courses/<int:course_id>")
@roles_required("student")
def student_course_detail(course_id):
    course = enrolled_course_or_404(course_id)
    submissions_by_assignment = {submission.assignment_id: submission for submission in Submission.query.filter_by(student_id=current_user.id).all()}
    grade_stats = build_course_grade_stats(current_user.id, course)
    return render_template("student/course_detail.html", course=course, submissions=submissions_by_assignment, grade_stats=grade_stats)


@student_bp.route("/assignments/<int:assignment_id>/submit", methods=["GET", "POST"])
@roles_required("student")
def submit_assignment(assignment_id):
    assignment = Assignment.query.get_or_404(assignment_id)
    enrolled_course_or_404(assignment.course_id)
    submission = Submission.query.filter_by(assignment_id=assignment.id, student_id=current_user.id).first()
    form = SubmissionForm(obj=submission)
    if form.validate_on_submit():
        if not submission:
            submission = Submission(assignment_id=assignment.id, student_id=current_user.id)
        submission.answer_text = form.answer_text.data.strip()
        db.session.add(submission)
        db.session.commit()
        flash("Ответ сохранен.", "success")
        return redirect(url_for("student.student_course_detail", course_id=assignment.course_id))
    return render_template("student/submission_form.html", form=form, assignment=assignment)


@student_bp.route("/grades")
@roles_required("student")
def grades():
    submissions_list = Submission.query.filter_by(student_id=current_user.id).order_by(Submission.submitted_at.desc()).all()
    course_stats = build_course_grade_stats(current_user.id)
    return render_template("student/grades.html", submissions=submissions_list, course_stats=course_stats)
