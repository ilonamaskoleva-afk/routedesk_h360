from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from backend.app.database import get_db
from backend.app.schemas.dto import ClassifyIn, ClassifyOut
from backend.app.core.security import get_current_user
from backend.app.models.entities import User, Department
# classify_text здесь — fallback-версия: предпросмотр не должен падать из-за модели.
from backend.app.services.classifier import classify_text_with_fallback as classify_text
from backend.app.services.dispatch import recommend_executor

router = APIRouter(prefix="/api", tags=["AI"])
v1_router = APIRouter(prefix="/api/v1", tags=["AI"])

@router.post("/classify", response_model=ClassifyOut)
@v1_router.post("/classify", response_model=ClassifyOut)
def classify(
    data: ClassifyIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = classify_text(data.text)
    if result["request_status"] == "off_topic":
        result["category"] = None
        result["department"] = "Не направляется исполнителю"
        result["department_id"] = None
        result["recommended_assignee"] = None
    else:
        department = db.query(Department).filter(
            Department.category == result["category"]
        ).first()
        if department:
            result["department"] = department.name
            result["department_id"] = department.id
            result["recommended_assignee"] = recommend_executor(db, department.id)
    return result
