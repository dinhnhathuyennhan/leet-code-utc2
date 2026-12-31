"""Quản lý lộ trình luyện tập (Admin)."""

from sqlmodel import Session

from app.modules.practice.schemas import (
    AdminStageResponse,
    RoadmapHealthResponse,
    StageCreateRequest,
    StageItemsRequest,
    StageReorderRequest,
    StageUpdateRequest,
)


def list_stages(session: Session) -> list[AdminStageResponse]:
    raise NotImplementedError


def create_stage(session: Session, data: StageCreateRequest) -> AdminStageResponse:
    raise NotImplementedError


def update_stage(
    session: Session, stage_id: int, data: StageUpdateRequest
) -> AdminStageResponse:
    raise NotImplementedError


def delete_stage(session: Session, stage_id: int) -> None:
    raise NotImplementedError


def replace_items(
    session: Session, stage_id: int, data: StageItemsRequest
) -> AdminStageResponse:
    raise NotImplementedError


def reorder_stages(session: Session, data: StageReorderRequest) -> list[AdminStageResponse]:
    raise NotImplementedError


def publish_stage(session: Session, stage_id: int) -> AdminStageResponse:
    raise NotImplementedError


def unpublish_stage(session: Session, stage_id: int) -> AdminStageResponse:
    raise NotImplementedError


def get_health(session: Session) -> RoadmapHealthResponse:
    raise NotImplementedError
