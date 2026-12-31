from fastapi import APIRouter, Depends, status
from sqlmodel import Session

from app.core.database import get_session
from app.core.dependencies import Role, require_role
from app.core.schemas import PathId
from app.models import User
from app.modules.practice import admin_service, submission_service
from app.modules.practice.schemas import (
    AdminStageResponse,
    RejudgeResponse,
    RoadmapHealthResponse,
    StageCreateRequest,
    StageItemsRequest,
    StageReorderRequest,
    StageUpdateRequest,
)

router = APIRouter(prefix="/admin", tags=["admin-roadmap"])


@router.get("/roadmap/stages", response_model=list[AdminStageResponse])
def list_stages_route(
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN)),
) -> list[AdminStageResponse]:
    return admin_service.list_stages(session)


@router.post(
    "/roadmap/stages", response_model=AdminStageResponse, status_code=status.HTTP_201_CREATED
)
def create_stage_route(
    data: StageCreateRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN)),
) -> AdminStageResponse:
    return admin_service.create_stage(session, data)


# Khai báo TRƯỚC `/{stage_id}` để FastAPI không nuốt "reorder" như một stage_id.
@router.patch("/roadmap/stages/reorder", response_model=list[AdminStageResponse])
def reorder_stages_route(
    data: StageReorderRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN)),
) -> list[AdminStageResponse]:
    return admin_service.reorder_stages(session, data)


@router.patch("/roadmap/stages/{stage_id}", response_model=AdminStageResponse)
def update_stage_route(
    stage_id: PathId,
    data: StageUpdateRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN)),
) -> AdminStageResponse:
    return admin_service.update_stage(session, stage_id, data)


@router.delete("/roadmap/stages/{stage_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_stage_route(
    stage_id: PathId,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN)),
) -> None:
    admin_service.delete_stage(session, stage_id)


@router.put("/roadmap/stages/{stage_id}/items", response_model=AdminStageResponse)
def replace_stage_items_route(
    stage_id: PathId,
    data: StageItemsRequest,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN)),
) -> AdminStageResponse:
    return admin_service.replace_items(session, stage_id, data)


@router.post("/roadmap/stages/{stage_id}/publish", response_model=AdminStageResponse)
def publish_stage_route(
    stage_id: PathId,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN)),
) -> AdminStageResponse:
    return admin_service.publish_stage(session, stage_id)


@router.post("/roadmap/stages/{stage_id}/unpublish", response_model=AdminStageResponse)
def unpublish_stage_route(
    stage_id: PathId,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN)),
) -> AdminStageResponse:
    return admin_service.unpublish_stage(session, stage_id)


@router.get("/roadmap/health", response_model=RoadmapHealthResponse)
def get_roadmap_health_route(
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN)),
) -> RoadmapHealthResponse:
    return admin_service.get_health(session)


@router.post("/practice/problems/{problem_id}/rejudge", response_model=RejudgeResponse)
def rejudge_problem_route(
    problem_id: PathId,
    session: Session = Depends(get_session),
    current_user: User = Depends(require_role(Role.ADMIN)),
) -> RejudgeResponse:
    return submission_service.rejudge_failed(session, problem_id)
