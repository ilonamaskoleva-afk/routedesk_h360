from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    database_url: str = "sqlite:///./routedesk.db"
    # Секреты не хранятся в коде: значения приходят из переменных окружения или .env.
    jwt_secret: str = ""
    jwt_expire_minutes: int = 480  # 8 часов
    demo_password: str = ""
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
    login_rate_limit_attempts: int = 10
    login_rate_limit_window_seconds: int = 300
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    def validate_secrets(self) -> None:
        missing = [
            name
            for name, value in (("JWT_SECRET", self.jwt_secret), ("DEMO_PASSWORD", self.demo_password))
            if not value
        ]
        if missing:
            raise RuntimeError(
                "Не заданы обязательные переменные окружения: "
                + ", ".join(missing)
                + ". Скопируйте .env.example в .env и заполните значения."
            )


settings = Settings()
