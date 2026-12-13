from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    database_url: str = "postgresql://reps:reps_secret@postgres:5432/reps_db"
    data_dir: str = "/app/data"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
