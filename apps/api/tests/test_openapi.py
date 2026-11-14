from localmate.main import app


def test_openapi_documents_authentication_without_sensitive_models() -> None:
    schema = app.openapi()
    paths = schema["paths"]
    assert "/api/v1/auth/register" in paths
    assert "/api/v1/consultations/requests" in paths
    assert "/api/v1/consultations/{consultation_id}/join" in paths
    assert "/api/v1/ai/itineraries" in paths
    assert "/api/v1/ai/itineraries/stream" in paths
    assert "/api/v1/auth/refresh" in paths
    assert "/api/v1/profiles/me" in paths
    assert "/api/v1/guides/onboarding/me" in paths
    assert "/api/v1/admin/guide-verifications" in paths
    assert "/api/v1/places/search" in paths
    assert "/api/v1/experiences" in paths
    assert "/api/v1/guide/experiences" in paths
    assert "/api/v1/guide/availability" in paths
    assert "/api/v1/bookings/quotes" in paths
    assert "/api/v1/payments/authorize" in paths
    assert "/api/v1/payments/webhooks/{provider_name}" in paths
    assert "/api/v1/admin/finance/summary" in paths
    assert "/api/v1/chat/conversations" in paths
    assert "/api/v1/chat/conversations/{conversation_id}/messages" in paths
    assert "/api/v1/notifications/preferences" in paths
    assert "/api/v1/bookings/{booking_id}/reschedule" in paths
    quote = schema["paths"]["/api/v1/bookings/quotes"]["post"]
    assert any(parameter["name"] == "Idempotency-Key" for parameter in quote["parameters"])
    assert "/api/v1/collections" in paths
    assert "/api/v1/admin/places" in paths
    serialized = str(schema).lower()
    assert "password_hash" not in serialized
    assert "refresh_token_hash" not in serialized
    assert "object_key" not in serialized
