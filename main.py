from datetime import datetime
from typing import List

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint, create_engine, func, select
from sqlalchemy.orm import Session, declarative_base, relationship, sessionmaker

DATABASE_URL = "mysql+pymysql://root:17062006@localhost:3306/registration_db"

engine = create_engine(DATABASE_URL, future=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)
Base = declarative_base()


class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(255), nullable=False)
    status = Column(String(20), nullable=False)
    enrollments = relationship("Enrollment", back_populates="student")


class Course(Base):
    __tablename__ = "courses"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    max_students = Column(Integer, nullable=False)
    status = Column(String(20), nullable=False)
    enrollments = relationship("Enrollment", back_populates="course")


class Enrollment(Base):
    __tablename__ = "enrollments"
    __table_args__ = (
        UniqueConstraint("student_id", "course_id", name="uq_student_course"),
    )

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id"), nullable=False)
    course_id = Column(Integer, ForeignKey("courses.id"), nullable=False)
    enrolled_at = Column(DateTime, nullable=False, default=datetime.utcnow)
    student = relationship("Student", back_populates="enrollments")
    course = relationship("Course", back_populates="enrollments")


class EnrollmentCreate(BaseModel):
    student_id: int
    course_id: int


class EnrollmentResponse(BaseModel):
    id: int
    student_id: int
    course_id: int
    enrolled_at: datetime

    class Config:
        orm_mode = True


class CourseInfo(BaseModel):
    id: int
    name: str

    class Config:
        orm_mode = True


class StudentCoursesResponse(BaseModel):
    student_id: int
    full_name: str
    courses: List[CourseInfo]


app = FastAPI()
Base.metadata.create_all(bind=engine)


def get_session() -> Session:
    return SessionLocal()


@app.post("/enrollments", response_model=EnrollmentResponse, status_code=status.HTTP_201_CREATED)
def create_enrollment(payload: EnrollmentCreate):
    with get_session() as session:
        student = session.get(Student, payload.student_id)
        if student is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

        course = session.get(Course, payload.course_id)
        if course is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Course not found")

        if student.status != "ACTIVE":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Student is not active")

        if course.status != "OPEN":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Course is not open")

        exists = session.scalar(
            select(Enrollment).where(
                Enrollment.student_id == payload.student_id,
                Enrollment.course_id == payload.course_id,
            )
        )
        if exists is not None:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Student already enrolled in this course")

        current_count = session.scalar(
            select(func.count()).select_from(Enrollment).where(Enrollment.course_id == payload.course_id)
        )
        if current_count is None:
            current_count = 0

        if current_count >= course.max_students:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Course has reached maximum capacity")

        enrollment = Enrollment(student_id=payload.student_id, course_id=payload.course_id)
        session.add(enrollment)
        session.commit()
        session.refresh(enrollment)
        return enrollment


@app.get("/students/{student_id}/courses", response_model=StudentCoursesResponse)
def get_student_courses(student_id: int):
    with get_session() as session:
        student = session.get(Student, student_id)
        if student is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found")

        course_rows = session.scalars(
            select(Course).join(Enrollment).where(Enrollment.student_id == student_id)
        ).all()
        return StudentCoursesResponse(
            student_id=student.id,
            full_name=student.full_name,
            courses=course_rows,
        )
