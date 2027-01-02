from fastapi import APIRouter

from app.api import (
    admin_roadmap,
    auth,
    classrooms,
    courses,
    enrollments,
    exams,
    lessons,
    practice,
    problems,
    submissions,
    tags,
    testcases,
    users,
    ai_review,
    judge0,
)

api_router = APIRouter()

api_router.include_router(users.router)
api_router.include_router(auth.router)
api_router.include_router(courses.router)
api_router.include_router(enrollments.router)
api_router.include_router(lessons.router)
api_router.include_router(exams.router)
api_router.include_router(problems.router)
api_router.include_router(submissions.router)
api_router.include_router(classrooms.router)
api_router.include_router(testcases.router)
api_router.include_router(tags.router)
api_router.include_router(ai_review.router)
api_router.include_router(ai_review.admin_router)
api_router.include_router(judge0.router)
api_router.include_router(practice.router)
api_router.include_router(admin_roadmap.router)
