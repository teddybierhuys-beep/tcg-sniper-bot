from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.services.overview import build_overview

router = APIRouter(prefix="/api/overview", tags=["overview"], dependencies=[Depends(get_current_user)])


@router.get("")
def overview(db: Session = Depends(get_db)) -> dict:
    return build_overview(db)
