"""Global search across courses, people, materials and announcements, scoped to the caller."""
from typing import Annotated, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.functions import auth as auth_functions
from app.api.functions import search as search_functions
from app.core.dependencies import get_db

router = APIRouter()


class SearchResult(BaseModel):
    type: str
    id: int
    title: str
    subtitle: Optional[str] = None
    href_hint: Optional[str] = None


class SearchResponse(BaseModel):
    query: str
    results: List[SearchResult]


@router.get("", response_model=SearchResponse)
async def global_search(
    q: str = Query(..., description="Search text, at least 2 characters"),
    types: Optional[str] = Query(None, description="Comma separated: courses,people,materials,announcements (default all)"),
    limit: int = Query(6, ge=1, le=25, description="Maximum results per type"),
    db: Session = Depends(get_db),
    current_user: Annotated[dict, Depends(auth_functions.get_current_user)] = None,
):
    text = q.strip()
    if len(text) < search_functions.MIN_QUERY_LENGTH:
        raise HTTPException(status_code=422, detail=f"Type at least {search_functions.MIN_QUERY_LENGTH} characters to search")
    if len(text) > 100:
        raise HTTPException(status_code=422, detail="The search text is too long")
    wanted = list(search_functions.TYPES)
    if types:
        wanted = [t.strip().lower() for t in types.split(",") if t.strip()]
        unknown = [t for t in wanted if t not in search_functions.TYPES]
        if unknown:
            raise HTTPException(status_code=422, detail=f"Unknown type(s): {', '.join(unknown)}. Use {', '.join(search_functions.TYPES)}")
    return SearchResponse(query=text, results=search_functions.search(db, current_user, text, wanted, limit))
