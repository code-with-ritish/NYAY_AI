"""Indian Legal Research Engine API routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.models import User
from backend.security import get_current_user
from backend.services.legal_research import search_indian_law

router = APIRouter(prefix="/api/research", tags=["Legal Research"])


@router.get("/search")
async def search_research(
    q: str = "",
    act_name: str = "",
    section: str = "",
    court_name: str = "",
    judge_name: str = "",
    year: int | None = None,
    citation: str = "",
    user: User = Depends(get_current_user),
):
    return await search_indian_law(
        query=q,
        act_name=act_name,
        section=section,
        court_name=court_name,
        judge_name=judge_name,
        year=year,
        citation=citation,
    )
