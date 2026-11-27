from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from backend.app.database import get_db
from backend.app.schemas.dto import ClassifyIn, ClassifyOut
from backend.app.core.security import get_current_user
from backend.app.models.entities import User, AIPrediction
from backend.app.models.entities import Department
from backend.app.services.classifier import classify_text, ClassifierError
from backend.app.services.dispatch import recommend_executor

router = APIRouter(prefix="/api", tags=["AI"])

@router.post("/classify", response_model=ClassifyOut)
def classify(
    data: ClassifyIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        result = classify_text(data.text)
    except ClassifierError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    department = db.query(Department).filter(
        Department.category == result["category"]
    ).first()
    if department:
        result["department"] = department.name
        result["recommended_assignee"] = recommend_executor(db, department.id)
    db.add(AIPrediction(
        ticket_id=None, text_hash=result["text_hash"],
        predicted_category=result["category"],
        confidence=result["confidence"], model_name=result["model_name"],
    ))
    db.commit()
    return result
