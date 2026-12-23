import os


class Settings:
    API_PORT: int = int(os.getenv("API_PORT", "8083"))
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql://hirelens:hirelens_dev@localhost:5438/hirelens",
    )
    AUTO_SEED: bool = os.getenv("AUTO_SEED", "true").lower() == "true"
    JWT_SECRET: str = os.getenv(
        "JWT_SECRET",
        "hirelens-v2-dev-jwt-secret-change-in-prod",
    )
    AI_PROVIDER: str = os.getenv("AI_PROVIDER", "auto")
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    OPENAI_API_KEY: str = os.getenv("OPENAI_API_KEY", "")
    EMBEDDING_DIM: int = 384
    RRF_K: int = 60


settings = Settings()
