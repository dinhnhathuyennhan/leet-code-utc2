from collections.abc import Iterable

from sqlmodel import Session, delete, select

from app.core.exceptions import InvalidFormatError
from app.models.entities import ProblemTag, Tag
from app.modules.tags.schemas import TagResponse


def _to_response(tag: Tag) -> TagResponse:
    return TagResponse(slug=tag.slug, name_vi=tag.name_vi, name_en=tag.name_en)


def list_tags(session: Session) -> list[TagResponse]:
    return [_to_response(tag) for tag in session.exec(select(Tag).order_by(Tag.sort_order)).all()]


def resolve_tags(session: Session, slugs: Iterable[str]) -> list[Tag]:
    """Đổi slug sang Tag theo đúng thứ tự gửi lên; slug không tồn tại thì 422."""
    slugs = list(slugs)
    if not slugs:
        return []
    found = {tag.slug: tag for tag in session.exec(select(Tag).where(Tag.slug.in_(slugs))).all()}
    unknown = [slug for slug in slugs if slug not in found]
    if unknown:
        raise InvalidFormatError(f"Tag không tồn tại: {', '.join(unknown)}")
    return [found[slug] for slug in slugs]


def unknown_tag_slugs(session: Session, slugs: Iterable[str]) -> list[str]:
    slugs = list(dict.fromkeys(slugs))
    if not slugs:
        return []
    known = set(session.exec(select(Tag.slug).where(Tag.slug.in_(slugs))).all())
    return [slug for slug in slugs if slug not in known]


def set_problem_tags(session: Session, problem_id: int, tags: list[Tag]) -> None:
    """Thay toàn bộ tag của đề. Không commit."""
    session.exec(delete(ProblemTag).where(ProblemTag.problem_id == problem_id))
    for tag in tags:
        session.add(ProblemTag(problem_id=problem_id, tag_id=tag.tag_id))


def copy_problem_tags(session: Session, source_problem_id: int, target_problem_id: int) -> None:
    for tag_id in session.exec(
        select(ProblemTag.tag_id).where(ProblemTag.problem_id == source_problem_id)
    ).all():
        session.add(ProblemTag(problem_id=target_problem_id, tag_id=tag_id))


def tags_by_problem(session: Session, problem_ids: Iterable[int]) -> dict[int, list[TagResponse]]:
    """Tag của nhiều đề bằng một truy vấn, mỗi đề theo ``sort_order``."""
    problem_ids = list(problem_ids)
    result: dict[int, list[TagResponse]] = {pid: [] for pid in problem_ids}
    if not problem_ids:
        return result
    rows = session.exec(
        select(ProblemTag.problem_id, Tag)
        .join(Tag, Tag.tag_id == ProblemTag.tag_id)
        .where(ProblemTag.problem_id.in_(problem_ids))
        .order_by(ProblemTag.problem_id, Tag.sort_order)
    ).all()
    for problem_id, tag in rows:
        result[problem_id].append(_to_response(tag))
    return result


def delete_problem_tags(session: Session, problem_id: int) -> None:
    """Xoá tag của đề trước khi xoá đề (SQLite trong test không bật ON DELETE CASCADE)."""
    session.exec(delete(ProblemTag).where(ProblemTag.problem_id == problem_id))
