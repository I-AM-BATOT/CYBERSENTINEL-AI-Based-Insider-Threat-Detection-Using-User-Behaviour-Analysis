from fastapi import APIRouter, Depends, HTTPException, Query

from ..security import current_user
from ..services.store import store

router = APIRouter(prefix="/api/users", tags=["users"], dependencies=[Depends(current_user)])


@router.get("")
def list_users(search: str | None = None, level: str | None = Query(None, pattern="^(low|medium|high)$"),
               sort: str = "max_risk", order: str = Query("desc", pattern="^(asc|desc)$"),
               page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=200)):
    return store.list_users(search, level, sort, order, page, page_size)


@router.get("/{user_id}")
def user_detail(user_id: str):
    detail = store.user_detail(user_id)
    if detail is None:
        raise HTTPException(404, f"User {user_id} not found")
    return detail
