from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.session import get_db
from app.services.demo import remove_demo_data, seed_demo_data

router = APIRouter(prefix="/api/demo", tags=["demo"], dependencies=[Depends(get_current_user)])


@router.post("/seed")
def seed(db: Session = Depends(get_db)) -> dict:
    seed_demo_data(db)
    return {"ok": True}


@router.delete("")
def remove(db: Session = Depends(get_db)) -> dict:
    return {"removed_rows": remove_demo_data(db)}
