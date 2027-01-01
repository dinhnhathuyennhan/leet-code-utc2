from fastapi import APIRouter, Depends, Query, status
from sqlmodel import Session

from app.core.database import get_session
from app.core.dependencies import Role, require_role
from app.core.schemas import MAX_DB_INT, MIN_DB_INT, PathId
from app.models import User
from app.modules.practice import daily_service, roadmap_service, submission_service
from app.modules.practice.schemas import (
    PracticeProblemResponse,
    PracticeSubmissionDetailResponse,
    PracticeSubmissionListResponse,
    RoadmapResponse,
    StageDetailResponse,
    TodayResponse,
)
from app.modules.submissions.judge0.schemas import (
    CodeRequest,
    RunResponse,
    SubmitAcceptedResponse,
)

router = APIRouter(prefix="/practice", tags=["practice"])


@router.get("/today", response_model=TodayResponse)
def get_today_route(
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.STUDENT)),
) -> TodayResponse:
    return daily_service.get_today(session, current_user)


@router.get("/roadmap", response_model=RoadmapResponse)
def get_roadmap_route(
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.STUDENT)),
) -> RoadmapResponse:
    return roadmap_service.get_roadmap(session, current_user)


@router.get("/stages/{stage_id}", response_model=StageDetailResponse)
def get_stage_route(
    stage_id: PathId,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.STUDENT)),
) -> StageDetailResponse:
    return roadmap_service.get_stage(session, stage_id, current_user)


@router.get("/problems/{problem_id}", response_model=PracticeProblemResponse)
def get_practice_problem_route(
    problem_id: PathId,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.STUDENT)),
) -> PracticeProblemResponse:
    return submission_service.get_problem(session, problem_id, current_user)


@router.post("/problems/{problem_id}/run", response_model=RunResponse)
def run_practice_code_route(
    problem_id: PathId,
    data: CodeRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.STUDENT)),
) -> RunResponse:
    return submission_service.run(session, problem_id, data, current_user)


@router.post(
    "/problems/{problem_id}/submissions",
    response_model=SubmitAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def submit_practice_code_route(
    problem_id: PathId,
    data: CodeRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.STUDENT)),
) -> SubmitAcceptedResponse:
    submission = submission_service.submit(session, problem_id, data, current_user)
    return SubmitAcceptedResponse(submission_id=submission.submission_id, status=submission.status)


@router.get("/submissions", response_model=PracticeSubmissionListResponse)
def list_practice_submissions_route(
    problem_id: int | None = Query(default=None, ge=MIN_DB_INT, le=MAX_DB_INT),
    page: int = Query(default=1, ge=1, le=MAX_DB_INT),
    page_size: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.STUDENT)),
) -> PracticeSubmissionListResponse:
    return submission_service.list_submissions(
        session, current_user, problem_id=problem_id, page=page, page_size=page_size
    )


@router.get("/submissions/{submission_id}", response_model=PracticeSubmissionDetailResponse)
def get_practice_submission_route(
    submission_id: PathId,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.STUDENT)),
) -> PracticeSubmissionDetailResponse:
    return submission_service.get_submission(session, submission_id, current_user)


@router.post(
    "/submissions/{submission_id}/regrade",
    response_model=SubmitAcceptedResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
def regrade_practice_submission_route(
    submission_id: PathId,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.STUDENT)),
) -> SubmitAcceptedResponse:
    submission = submission_service.regrade(session, submission_id, current_user)
    return SubmitAcceptedResponse(submission_id=submission.submission_id, status=submission.status)
