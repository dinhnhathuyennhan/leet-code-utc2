"""Kiểm tra dữ liệu vào của API quản lý lộ trình, và log khi bài nộp không còn."""

import logging

import pytest
from pydantic import ValidationError

from app.core.exceptions import AppError
from app.modules.practice import progress
from app.modules.practice.schemas import (
    StageCreateRequest,
    StageItemsRequest,
    StageUpdateRequest,
)

INVALID = (AppError, ValidationError)


def test_create_stage_strips_title_and_defaults_texts():
    data = StageCreateRequest(title_vi="  Mảng  ", title_en="Array")

    assert data.title_vi == "Mảng"
    assert (data.summary_vi, data.summary_en, data.reading_vi, data.reading_en) == ("",) * 4


@pytest.mark.parametrize("schema", [StageCreateRequest, StageUpdateRequest])
@pytest.mark.parametrize("field", ["title_vi", "title_en"])
@pytest.mark.parametrize("value", ["", "   ", None, "x" * 256])
def test_invalid_title_is_rejected(schema, field, value):
    payload = {"title_vi": "Mảng", "title_en": "Array", field: value}

    with pytest.raises(INVALID):
        schema(**payload)


def test_title_of_255_characters_is_accepted():
    assert len(StageUpdateRequest(title_vi="x" * 255).title_vi) == 255


def test_update_stage_keeps_only_sent_fields():
    assert StageUpdateRequest().model_dump(exclude_unset=True) == {}
    assert StageUpdateRequest(reading_vi="").model_dump(exclude_unset=True) == {"reading_vi": ""}


def test_stage_items_reject_duplicate_problem():
    with pytest.raises(INVALID):
        StageItemsRequest(items=[
            {"problem_id": 1, "section": "practice"},
            {"problem_id": 1, "section": "apply"},
        ])


def test_stage_items_reject_unknown_section():
    with pytest.raises(INVALID):
        StageItemsRequest(items=[{"problem_id": 1, "section": "bonus"}])


def test_stage_items_keep_order_and_allow_empty():
    data = StageItemsRequest(items=[
        {"problem_id": 2, "section": "apply"}, {"problem_id": 1, "section": "practice"},
    ])

    assert [item.problem_id for item in data.items] == [2, 1]
    assert StageItemsRequest(items=[]).items == []


def test_record_accepted_logs_when_submission_is_missing(engine, caplog):
    with caplog.at_level(logging.INFO, logger=progress.logger.name):
        assert progress.record_accepted(7, engine) is None

    assert any("7" in record.getMessage() for record in caplog.records)
