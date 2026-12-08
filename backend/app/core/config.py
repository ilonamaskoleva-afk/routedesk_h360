from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str = "sqlite:///./routedesk.db"
    jwt_secret: str = "development-only-change-me"
    jwt_expire_minutes: int = 720
    demo_password: str = "demo12345"
    classifier_mode: str = "smart"
    transformer_model_name: str = "ai-forever/sbert_large_nlu_ru"
    transformer_device: str = "cpu"
    finetuned_classifier_model_path: str = "ml/models/rubert"
    rubert_review_threshold: float = 0.65
    rubert_review_margin: float = 0.15
    ollama_base_url: str = "http://127.0.0.1:11434"
    manager_llm_model: str = "qwen2.5:3b"
    manager_llm_timeout_seconds: int = 180
    cors_origins: list[str] = ["http://localhost:5500", "http://127.0.0.1:5500"]
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
