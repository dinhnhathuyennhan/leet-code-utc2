from fastapi import APIRouter, Depends
from sqlmodel import Session
from starlette import status

from app.core.database import get_session
from app.core.dependencies import Role, get_current_user, require_role
from app.models import User
from app.modules.exams import service as exam_service
from app.modules.exams.schemas import (
    AttemptResultResponse,
    AttemptStartResponse,
    AttemptSubmitRequest,
    DraftSaveRequest,
    ExamAllowanceRequest,
    ExamAttemptsResponse,
    ExamCreateRequest,
    ExamProblemAttachRequest,
    ExamResponse,
    ExamRunRequest,
    ExamUpdateRequest,
    ProblemSubmitResponse,
    StudentExamResponse,
    TeacherAttemptDetailResponse,
)
from app.modules.problems.schemas import ProblemCreateRequest, ProblemDetailResponse
from app.modules.submissions.judge0.schemas import CodeRequest, RunResponse

router = APIRouter(tags=["exam"])

BASE = "/courses/{course_id}/exams"


# ---------- giáo viên / admin ----------

@router.get(BASE, response_model=list[ExamResponse])
def list_exams_route(
    course_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN, Role.TEACHER)),
) -> list[ExamResponse]:
    return exam_service.list_exams(session, course_id, current_user)


@router.post(BASE, response_model=ExamResponse, status_code=status.HTTP_201_CREATED)
def create_exam_route(
    course_id: str, data: ExamCreateRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.TEACHER)),
) -> ExamResponse:
    return exam_service.create_exam(session, course_id, data, current_user)


@router.get(BASE + "/{exam_id}", response_model=ExamResponse)
def get_exam_route(
    course_id: str, exam_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN, Role.TEACHER)),
) -> ExamResponse:
    return exam_service.get_exam(session, course_id, exam_id, current_user)


@router.patch(BASE + "/{exam_id}", response_model=ExamResponse)
def update_exam_route(
    course_id: str, exam_id: int, data: ExamUpdateRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.TEACHER)),
) -> ExamResponse:
    return exam_service.update_exam(session, course_id, exam_id, data, current_user)


@router.delete(BASE + "/{exam_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_exam_route(
    course_id: str, exam_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.TEACHER)),
):
    exam_service.delete_exam(session, course_id, exam_id, current_user)


@router.post(BASE + "/{exam_id}/problems", response_model=ExamResponse)
def add_exam_problems_route(
    course_id: str, exam_id: int, data: ExamProblemAttachRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.TEACHER)),
) -> ExamResponse:
    return exam_service.add_bank_problems(session, course_id, exam_id, data.problem_ids, current_user)


@router.post(
    BASE + "/{exam_id}/problems/new",
    response_model=ProblemDetailResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_exam_problem_route(
    course_id: str, exam_id: int, data: ProblemCreateRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.TEACHER)),
) -> ProblemDetailResponse:
    return exam_service.create_exam_problem(session, course_id, exam_id, data, current_user)


@router.get(BASE + "/{exam_id}/problems/{problem_id}", response_model=ProblemDetailResponse)
def get_exam_problem_route(
    course_id: str, exam_id: int, problem_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN, Role.TEACHER)),
) -> ProblemDetailResponse:
    return exam_service.get_exam_problem(session, course_id, exam_id, problem_id, current_user)


@router.delete(BASE + "/{exam_id}/problems/{problem_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_exam_problem_route(
    course_id: str, exam_id: int, problem_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.TEACHER)),
):
    exam_service.delete_exam_problem(session, course_id, exam_id, problem_id, current_user)


@router.get(BASE + "/{exam_id}/attempts", response_model=ExamAttemptsResponse)
def list_exam_attempts_route(
    course_id: str, exam_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN, Role.TEACHER)),
) -> ExamAttemptsResponse:
    return exam_service.list_exam_attempts(session, course_id, exam_id, current_user)


@router.get(BASE + "/{exam_id}/attempts/{attempt_id}", response_model=TeacherAttemptDetailResponse)
def get_attempt_detail_route(
    course_id: str, exam_id: int, attempt_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN, Role.TEACHER)),
) -> TeacherAttemptDetailResponse:
    return exam_service.get_attempt_detail_for_teacher(
        session, course_id, exam_id, attempt_id, current_user
    )


@router.post(BASE + "/{exam_id}/students/{student_id}/allowance", response_model=ExamAttemptsResponse)
def grant_attempts_route(
    course_id: str, exam_id: int, student_id: str, data: ExamAllowanceRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.TEACHER)),
) -> ExamAttemptsResponse:
    return exam_service.grant_attempts(session, course_id, exam_id, student_id, data, current_user)


# ---------- sinh viên ----------

@router.get("/student" + BASE, response_model=list[StudentExamResponse])
def list_student_exams_route(
    course_id: str,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[StudentExamResponse]:
    return exam_service.list_student_exams(session, course_id, current_user)


@router.get("/student" + BASE + "/{exam_id}", response_model=StudentExamResponse)
def get_student_exam_route(
    course_id: str, exam_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> StudentExamResponse:
    return exam_service.get_student_exam(session, course_id, exam_id, current_user)


@router.post(
    "/student" + BASE + "/{exam_id}/attempts",
    response_model=AttemptStartResponse,
    status_code=status.HTTP_201_CREATED,
)
def start_attempt_route(
    course_id: str, exam_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> AttemptStartResponse:
    return exam_service.start_attempt(session, course_id, exam_id, current_user)


@router.put("/exam-attempts/{attempt_id}/drafts", status_code=status.HTTP_204_NO_CONTENT)
def save_drafts_route(
    attempt_id: int, data: DraftSaveRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    exam_service.save_drafts(session, attempt_id, data.items, current_user)


@router.post("/exam-attempts/{attempt_id}/run", response_model=RunResponse)
def run_in_attempt_route(
    attempt_id: int, data: ExamRunRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> RunResponse:
    return exam_service.run_in_attempt(session, attempt_id, data, current_user)


@router.post(
    "/exam-attempts/{attempt_id}/problems/{problem_id}/submit",
    response_model=ProblemSubmitResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def submit_problem_route(
    attempt_id: int, problem_id: int, data: CodeRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> ProblemSubmitResponse:
    return exam_service.submit_problem(session, attempt_id, problem_id, data, current_user)


@router.post("/exam-attempts/{attempt_id}/submit", response_model=AttemptResultResponse)
def submit_attempt_route(
    attempt_id: int, data: AttemptSubmitRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> AttemptResultResponse:
    return exam_service.submit_attempt(session, attempt_id, data, current_user)


@router.get("/exam-attempts/{attempt_id}/result", response_model=AttemptResultResponse)
def get_attempt_result_route(
    attempt_id: int,
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> AttemptResultResponse:
    return exam_service.get_attempt_result(session, attempt_id, current_user)
