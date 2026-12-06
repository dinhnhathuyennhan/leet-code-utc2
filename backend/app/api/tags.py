from fastapi import APIRouter, Depends
from sqlmodel import Session

from app.core.database import get_session
from app.core.dependencies import get_current_user
from app.models import User
from app.modules.tags import service as tag_service
from app.modules.tags.schemas import TagResponse

router = APIRouter(tags=["tags"])


@router.get("/tags", response_model=list[TagResponse])
def list_tags_route(
    session: Session = Depends(get_session),
    current_user: User = Depends(get_current_user),
) -> list[TagResponse]:
    return tag_service.list_tags(session)
