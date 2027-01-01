"""Tập hợp mọi model SQLModel.

Import package này là đủ để ``SQLModel.metadata`` thấy tất cả bảng
(Alembic, ``create_all`` trong test đều dựa vào điều đó).
"""

from app.models.entities import (
    AIReviewUsage,
    Class,
    Course,
    DailyProblem,
    Enrollment,
    Exam,
    ExamAllowance,
    ExamAttempt,
    ExamDraft,
    Lesson,
    LoginAttempt,
    Problem,
    ProblemSolve,
    ProblemTag,
    RoadmapItem,
    RoadmapStage,
    StreakDay,
    StudentStage,
    Submission,
    Tag,
    Testcase,
    User,
)

__all__ = [
    "AIReviewUsage",
    "Class",
    "Course",
    "DailyProblem",
    "Enrollment",
    "Exam",
    "ExamAllowance",
    "ExamAttempt",
    "ExamDraft",
    "Lesson",
    "LoginAttempt",
    "Problem",
    "ProblemSolve",
    "ProblemTag",
    "RoadmapItem",
    "RoadmapStage",
    "StreakDay",
    "StudentStage",
    "Submission",
    "Tag",
    "Testcase",
    "User",
]

# Nạp sẵn danh sách tag khi create_all (test); DB thật nạp bằng migration.
import app.modules.tags.catalog  # noqa: F401
