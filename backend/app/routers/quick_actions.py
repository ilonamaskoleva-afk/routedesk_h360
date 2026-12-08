from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.core.security import get_current_user
from backend.app.database import get_db
from backend.app.models.entities import Department, Device, Location, User
from backend.app.services.quick_actions import get_quick_action, get_quick_actions_config

router = APIRouter(prefix="/api/v1", tags=["quick actions"])


@router.get("/quick-actions")
def list_quick_actions(
    _user: User = Depends(get_current_user),
):
    return {
        "actions": [
            {key: action[key] for key in ("id", "icon", "title")}
            for action in get_quick_actions_config()["actions"]
        ]
    }


@router.get("/quick-actions/{action_id}")
def get_quick_action_details(
    action_id: str,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    action = get_quick_action(action_id)
    if action is None:
        raise HTTPException(status_code=404, detail="Quick action not found")

    result = {
        key: value
        for key, value in action.items()
        if key not in {"dictionaries", "subcategory", "icon", "title"}
    }
    category = action.get("category")
    department = db.query(Department).filter(Department.category == category).first() if category else None
    result["department_id"] = department.id if department else None
    result["department_name"] = department.name if department else None
    result["dictionaries"] = {
        field: {
            **definition,
            "source": f"/api/v1/references/{definition['source']}"
            if definition.get("type") == "select"
            else None,
        }
        for field, definition in action.get("dictionaries", {}).items()
    }
    return result


@router.get("/references/{reference_type}")
def get_reference_values(
    reference_type: str,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if reference_type == "locations":
        rows = db.query(Location).filter(Location.is_active.is_(True)).order_by(Location.name).all()
        return {
            "items": [
                {
                    "id": item.id,
                    "name": item.name,
                    "building": item.building,
                    "floor": item.floor,
                    "room_number": item.room_number,
                }
                for item in rows
            ]
        }
    if reference_type == "devices":
        rows = db.query(Device).filter(Device.is_active.is_(True)).order_by(Device.name).all()
        return {
            "items": [
                {
                    "id": item.id,
                    "name": item.name,
                    "inventory_number": item.inventory_number,
                    "location_id": item.location_id,
                }
                for item in rows
            ]
        }
    raise HTTPException(status_code=404, detail="Reference list not found")
