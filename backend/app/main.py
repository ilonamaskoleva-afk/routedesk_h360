from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from backend.app.database import Base, engine, SessionLocal
from backend.app.models.entities import User, Department
from backend.app.core.security import hash_password
from backend.app.core.config import settings
from backend.app.routers import auth, classification, tickets, analytics, notifications

app = FastAPI(title="RouteDesk API", version="0.1.0",
              description="MVP backend for internal request classification and routing")

# CORS - разрешаем запросы с фронтенда
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Authorization", "Content-Type"],
)

@app.on_event("startup")
def startup():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        departments = [
            ("IT-отдел", "IT"),
            ("Административно-хозяйственный отдел", "АХО"),
            ("Отдел кадров", "Кадры"),
            ("Бухгалтерия", "Бухгалтерия"),
            ("Учебное управление", "Учебный отдел"),
        ]
        for name, category in departments:
            if not db.query(Department).filter_by(category=category).first():
                db.add(Department(name=name, category=category))
        db.commit()
        dep_map = {d.category: d.id for d in db.query(Department).all()}
        demo_users = [
            ("employee@example.com", "Демо Сотрудник", "employee", None),
            ("executor@example.com", "Демо Исполнитель", "executor", "IT"),
            ("manager@example.com", "Демо Руководитель", "manager", None),
        ]
        for email, name, role, category in demo_users:
            if not db.query(User).filter_by(email=email).first():
                db.add(User(email=email, full_name=name, role=role,
                            department_id=dep_map.get(category),
                            password_hash=hash_password(settings.demo_password)))
        db.commit()
    finally:
        db.close()

@app.get("/health")
def health():
    return {"status": "ok"}

app.include_router(auth.router)
app.include_router(classification.router)
app.include_router(tickets.router)
app.include_router(analytics.router)
app.include_router(notifications.router)
