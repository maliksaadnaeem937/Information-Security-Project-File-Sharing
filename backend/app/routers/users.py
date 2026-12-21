from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
import uuid

router = APIRouter(prefix="/users", tags=["Users"])


class UserSearchItem(BaseModel):
    """Minimal user identity returned when searching for sharing recipients."""

    model_config = ConfigDict(from_attributes=True)

    user_id: uuid.UUID
    username: str
    email: str


@router.get("/search", response_model=list[UserSearchItem])
def search_users(
    q: str = Query(..., min_length=1, max_length=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[User]:
    """Search registered users by username or email for ACL sharing."""
    term = f"%{q.strip()}%"
    return list(
        db.scalars(
            select(User)
            .where(
                User.user_id != current_user.user_id,
                User.is_active.is_(True),
                or_(User.username.ilike(term), User.email.ilike(term)),
            )
            .order_by(User.username.asc())
            .limit(10)
        ).all()
    )
