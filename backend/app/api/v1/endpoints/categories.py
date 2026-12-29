"""Issue categories read endpoint (/api/v1/categories)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.issue_category import IssueCategory
from app.schemas.issue import IssueCategorySummary

router = APIRouter(prefix="/categories", tags=["Categories"])


@router.get(
    "",
    response_model=list[IssueCategorySummary],
    summary="List available civic issue categories",
)
def list_categories(
    include_inactive: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> list[IssueCategorySummary]:
    """Return civic issue categories seeded in PostgreSQL."""
    stmt = select(IssueCategory)
    if not include_inactive:
        stmt = stmt.where(IssueCategory.is_active.is_(True))
    stmt = stmt.order_by(IssueCategory.id.asc())
    categories = db.scalars(stmt).all()
    return [IssueCategorySummary.model_validate(cat) for cat in categories]
