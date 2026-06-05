import os

from sqlalchemy import inspect

from app.extensions import db
from app.domain import Assignment, Course, Enrollment, Grade, Role, Submission, User


def register_cli(app):
    @app.cli.command("init-db")
    def init_db():
        db.create_all()
        print("Database tables created.")

    @app.cli.command("upgrade-db")
    def upgrade_db():
        db.create_all()
        inspector = inspect(db.engine)
        assignment_columns = {column["name"] for column in inspector.get_columns("assignments")}
        with db.engine.begin() as connection:
            if "material_filename" not in assignment_columns:
                connection.exec_driver_sql("ALTER TABLE assignments ADD COLUMN material_filename VARCHAR(255)")
                print("Added assignments.material_filename")
            if "material_original_filename" not in assignment_columns:
                connection.exec_driver_sql("ALTER TABLE assignments ADD COLUMN material_original_filename VARCHAR(255)")
                print("Added assignments.material_original_filename")
        os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
        print("Database upgraded.")

    @app.cli.command("seed-db")
    def seed_db():
        db.drop_all()
        db.create_all()

        roles = [
            Role(name="admin", description="Администратор"),
            Role(name="teacher", description="Преподаватель"),
            Role(name="student", description="Студент"),
        ]
        db.session.add_all(roles)
        db.session.flush()
        role_by_name = {role.name: role for role in roles}

        admin = User(username="admin", email="admin@example.com", full_name="Администратор", role=role_by_name["admin"])
        teacher = User(username="teacher", email="teacher@example.com", full_name="Иван Петров", role=role_by_name["teacher"])
        student = User(username="student", email="student@example.com", full_name="Анна Смирнова", role=role_by_name["student"])
        student2 = User(username="student2", email="student2@example.com", full_name="Дмитрий Волков", role=role_by_name["student"])
        for user in [admin, teacher, student, student2]:
            user.set_password("password")
        db.session.add_all([admin, teacher, student, student2])
        db.session.flush()

        course = Course(
            title="Python для веб-разработки",
            description="Основы Flask, шаблонов, ORM и безопасной авторизации.",
            teacher=teacher,
        )
        db.session.add(course)
        db.session.flush()

        assignment = Assignment(
            course=course,
            title="Создать Flask Blueprint",
            description="Опишите структуру blueprint и реализуйте простой маршрут.",
            material_filename="sample_blueprint_material.txt",
            material_original_filename="sample_blueprint_material.txt",
        )
        os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
        with open(os.path.join(app.config["UPLOAD_FOLDER"], "sample_blueprint_material.txt"), "w", encoding="utf-8") as file:
            file.write("Учебный материал: пример структуры Flask Blueprint.\n")
        db.session.add(assignment)
        db.session.add_all([
            Enrollment(student=student, course=course),
            Enrollment(student=student2, course=course),
        ])
        db.session.flush()

        submission = Submission(
            assignment=assignment,
            student=student,
            answer_text="Blueprint выделяет модуль приложения с собственными маршрутами и шаблонами.",
        )
        db.session.add(submission)
        db.session.flush()
        db.session.add(Grade(submission=submission, score=92, feedback="Хороший ответ, структура описана верно."))
        db.session.commit()

        print("Seed data created. Login: admin/teacher/student/student2, password: password")
