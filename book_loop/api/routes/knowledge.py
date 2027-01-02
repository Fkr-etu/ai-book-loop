from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from book_loop.api.dependencies import get_container, get_current_user
from book_loop.domain.models import UserPublic
from book_loop.infrastructure.container import Container

router = APIRouter(prefix="/api/knowledge-summaries", tags=["knowledge"])


@router.get("")
def list_knowledge_summaries(request: Request, container: Container = Depends(get_container)) -> dict[str, Any]:
    current_user: UserPublic = get_current_user(request)
    summaries = container.get_knowledge_summaries().execute(owner_id=current_user.id)
    return {"summaries": [summary.model_dump(mode="json") for summary in summaries]}
