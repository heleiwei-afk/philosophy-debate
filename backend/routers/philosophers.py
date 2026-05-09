"""哲学家相关接口"""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Philosopher, Topic
from ..schemas import PhilosopherOut, PresetTopicOut

router = APIRouter()


@router.get("", response_model=list[PhilosopherOut])
def list_philosophers(db: Session = Depends(get_db)):
    items = db.query(Philosopher).order_by(Philosopher.era_year).all()
    return items


@router.get("/preset-topics", response_model=list[PresetTopicOut])
def list_preset_topics(db: Session = Depends(get_db)):
    return db.query(Topic).filter(Topic.is_preset == True).order_by(Topic.id).all()
