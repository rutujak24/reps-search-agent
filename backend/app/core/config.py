from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql://reps:reps_secret@postgres:5432/reps_db"
    data_dir: str = "/app/data"

    qdrant_host: str = "qdrant"
    qdrant_port: int = 6333
    qdrant_path: str = ""
    qdrant_collection: str = "reps_knowledge"
    embed_model: str = "BAAI/bge-small-en-v1.5"
    seed_zip_path: str = "/app/seed_data.zip"
    frontend_dir: str = ""

    top_k: int = 6
    min_relevance_score: float = 0.42

    llm_provider: str = "gemini"
    gemini_api_key: str = ""
    gemini_chat_model: str = "gemini-2.5-flash"
    openai_api_key: str = ""
    openai_chat_model: str = "gpt-4o-mini"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


settings = Settings()
