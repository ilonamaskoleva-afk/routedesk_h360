from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str = "sqlite:///./routedesk.db"
    jwt_secret: str = "development-only-change-me"
    jwt_expire_minutes: int = 720
    demo_password: str = "demo12345"
    classifier_mode: str = "smart"
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
