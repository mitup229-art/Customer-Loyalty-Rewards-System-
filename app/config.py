from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "Customer Loyalty Rewards System"
    SECRET_KEY: str = "loyalty-rewards-development-secret-key-32-chars-min"
    DATABASE_URL: str = "sqlite:///./loyalty.db"

    # Google OAuth credentials
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/auth/google/callback"

    # Admin access configuration
    ADMIN_EMAILS: str = "factory.owner@example.com,admin@example.com"

    # Testing & Demo mode
    ENABLE_DEV_LOGIN: bool = True

    # Fraud prevention and rate-limiting rules
    MAX_FAILED_REDEMPTION_ATTEMPTS: int = 5
    LOCKOUT_MINUTES: int = 15
    DAILY_REDEMPTION_CAP_PER_USER: int = 20

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    @property
    def admin_email_list(self) -> List[str]:
        return [email.strip().lower() for email in self.ADMIN_EMAILS.split(",") if email.strip()]


settings = Settings()
