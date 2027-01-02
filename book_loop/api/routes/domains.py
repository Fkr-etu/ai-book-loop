from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from book_loop.api.dependencies import get_container, get_current_user
from book_loop.infrastructure.container import Container

router = APIRouter(prefix="/api/domains", tags=["domains"])


@router.get("")
def list_domains(request: Request, container: Container = Depends(get_container)) -> dict[str, Any]:
    get_current_user(request)
    return {"domains": container.list_domain_profiles()}
