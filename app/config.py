from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = (
        "postgresql+psycopg2://postgres:postgres@localhost:5432/event_processor"
    )

    advantage_base_url: str = "https://my.advantage.com"
    advantage_token: str = "test-token"
    advantage_click_path: str = "/api/v3/click/"

    payout_currency: str = "USD"
    click_spend_currency: str = "USD"

    outbox_worker_interval_seconds: float = 1.0
    outbox_batch_size: int = 100
    outbox_processing_timeout_minutes: int = 5
    outbox_max_retry_delay_seconds: int = 3600
    http_timeout_seconds: float = 10.0

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
    )


settings = Settings()