from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    environment: Literal["development", "test", "staging", "production"] = "development"
    log_level: str = "INFO"
    database_url: str = "postgresql+asyncpg://localmate:localmate@postgres:5432/localmate"
    redis_url: str = "redis://redis:6379/0"
    celery_broker_url: str = "amqp://guest:guest@rabbitmq:5672//"
    celery_result_backend: str = "redis://redis:6379/1"
    jwt_secret_key: str = "development-only-change-me-at-least-32-characters"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    verification_token_hours: int = 24
    email_verification_required: bool = True
    password_reset_minutes: int = 30
    auth_rate_limit: int = 10
    auth_rate_window_seconds: int = 60
    google_client_id: str | None = None
    apple_client_id: str | None = None
    object_storage_endpoint: str = "http://minio:9000"
    object_storage_public_endpoint: str = "http://localhost:9000"
    object_storage_bucket: str = "localmate-private"
    object_storage_access_key: str = "localmate"
    object_storage_secret_key: str = "localmate-development-secret"
    signed_url_seconds: int = 300
    verification_provider: str = "manual"
    max_verification_document_bytes: int = 10_000_000
    maps_provider: str = "local"
    weather_provider: str = "local"
    accommodation_provider: str = "local"
    google_maps_api_key: str | None = None
    mapbox_access_token: str | None = None
    provider_cache_seconds: int = 300
    booking_quote_minutes: int = 15
    stay_hold_minutes: int = 15
    stay_owner_confirmation_hours: int = 24
    booking_request_hours: int = 24
    payment_provider: str = "local"
    stripe_secret_key: str | None = None
    stripe_webhook_secret: str | None = None
    platform_commission_bps: int = 1500
    default_tax_bps: int = 0
    payout_delay_days: int = 2
    message_retention_days: int = 730
    max_chat_attachment_bytes: int = 10_000_000
    notification_max_attempts: int = 5
    notification_retry_base_seconds: int = 30
    consultation_provider: str = "fake"
    consultation_webhook_secret: str = "local-consultation-webhook"
    consultation_request_seconds: int = 90
    consultation_max_minutes: int = 60
    consultation_room_token_seconds: int = 600
    ai_provider: str = "fake"
    ai_max_input_tokens: int = 8000
    ai_max_output_tokens: int = 12000
    ai_max_cost_micros_per_request: int = 500_000
    ai_daily_cost_limit_micros: int = 2_000_000
    location_session_max_hours: int = 12
    location_update_min_seconds: int = 5
    location_retention_hours: int = 24
    review_edit_window_days: int = 14
    review_rate_limit: int = 5
    review_rate_window_seconds: int = 3600
    safety_evidence_retention_days: int = 365
    safety_case_retention_days: int = 2555
    max_safety_evidence_bytes: int = 15_000_000
    global_rate_limit: int = 300
    global_rate_window_seconds: int = 60
    request_body_limit_bytes: int = 16_000_000
    account_deletion_grace_days: int = 30
    analytics_retention_days: int = 730
    admin_step_up_retention_days: int = 30
    sentry_dsn: str | None = None
    sentry_traces_sample_rate: float = 0.05
    otel_exporter_otlp_endpoint: str | None = None
    otel_service_name: str = "localmate-api"
    metrics_token: str | None = None
    field_encryption_key: str | None = None
    database_ssl_mode: Literal["disable", "prefer", "require", "verify-full"] = "prefer"
    smtp_host: str = "mailpit"
    smtp_port: int = 1025
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_starttls: bool = False
    email_from: str = "LocalMate AI <no-reply@localmate.test>"
    web_base_url: str = "http://localhost:3000"

    @model_validator(mode="after")
    def validate_production_secrets(self) -> "Settings":
        if self.environment in {"staging", "production"}:
            weak = ("development", "replace", "localmate")
            values = (self.jwt_secret_key, self.object_storage_secret_key)
            if any(any(marker in value.lower() for marker in weak) for value in values):
                raise ValueError("Staging and production require externally managed secrets")
            if len(self.jwt_secret_key) < 48 or not self.field_encryption_key:
                raise ValueError("Production JWT and field-encryption keys are required")
            if self.database_ssl_mode not in {"require", "verify-full"}:
                raise ValueError("Encrypted database transport is required")
            if not self.smtp_starttls or not self.smtp_username or not self.smtp_password:
                raise ValueError("Authenticated TLS email delivery is required")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
