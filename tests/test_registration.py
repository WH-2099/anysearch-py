from __future__ import annotations

import pytest
from pytest_httpserver import HTTPServer

from anysearch_py import (
    APIError,
    AsyncClient,
    Client,
    EmailRegistrationResponse,
    HTTPStatusError,
    ResponseValidationError,
)
from tests.support import resolve, sample


async def test_email_registration(
    rest_client: Client | AsyncClient, server: HTTPServer
) -> None:
    email = "reader@example.org"
    server.expect_ordered_request(
        "/v1/auth/email/register", method="POST", json={"email": email}
    ).respond_with_json(
        {
            "code": 0,
            "message": "success",
            "data": {
                "username": email,
                "email": email,
                "login_url": "https://www.anysearch.com/login",
                "api_key": {
                    "name": "default",
                    "key": "local-email-key",
                    "rate_limit": 20,
                },
            },
        },
        headers={"X-Request-ID": "proxy-id, registration-id"},
    )
    response = await resolve(rest_client.register_email(email))
    assert response.request_id == "registration-id"
    assert response.data.api_key.key.get_secret_value() == "local-email-key"
    assert response.data.api_key.rate_limit == 20
    assert "local-email-key" not in response.model_dump_json()
    assert "Authorization" not in server.log[0][0].headers


async def test_bot_registration(
    rest_client: Client | AsyncClient, server: HTTPServer
) -> None:
    server.expect_ordered_request(
        "/v1/api/bot/challenge", method="POST", json={}
    ).respond_with_json({
        "code": 0,
        "message": "success",
        "data": {
            "challenge_id": "local-challenge",
            "problem": "Give the sum and product of 2 and 3.",
            "expires_in": 60,
            "answers_required": 2,
            "hint": "Separate the answers with a comma.",
        },
    })
    challenge = (await resolve(rest_client.get_bot_challenge())).data
    assert challenge.answers_required == 2
    server.expect_ordered_request(
        "/v1/api/bot/register",
        method="POST",
        json={"challenge_id": "local-challenge", "answer": "5,6"},
    ).respond_with_json({
        "code": 0,
        "message": "success",
        "data": {
            "username": "local-agent",
            "password": "local-password",
            "api_key": "local-agent-key",
            "expires_at": None,
        },
    })
    response = await resolve(rest_client.register_bot(challenge.challenge_id, "5,6"))
    assert response.data.password.get_secret_value() == "local-password"
    assert response.data.api_key.get_secret_value() == "local-agent-key"
    assert all(
        value not in repr(response) for value in ("local-password", "local-agent-key")
    )
    assert all("Authorization" not in request.headers for request, _ in server.log)


async def test_registration_errors(
    rest_client: Client | AsyncClient, server: HTTPServer
) -> None:
    invalid = sample("rest_invalid_email")
    server.expect_ordered_request("/v1/auth/email/register").respond_with_json(
        invalid["body"], status=invalid["status"], headers=invalid["headers"]
    )
    with pytest.raises(APIError, match="invalid_email") as email_error:
        await resolve(rest_client.register_email("invalid"))
    assert type(email_error.value) is APIError
    assert email_error.value.code == 40001
    assert (
        email_error.value.request_id
        == invalid["headers"]["x-request-id"].split(", ")[0]
    )

    expired = sample("rest_expired_challenge")
    server.expect_ordered_request("/v1/api/bot/register").respond_with_json(
        expired["body"], status=expired["status"], headers=expired["headers"]
    )
    with pytest.raises(HTTPStatusError) as bot_error:
        await resolve(rest_client.register_bot("invalid", "0"))
    assert bot_error.value.status == 410
    assert bot_error.value.request_id == expired["body"]["data"]["request_id"]


def test_malformed_credential_response_omits_plaintext_from_error() -> None:
    with pytest.raises(ResponseValidationError) as caught:
        EmailRegistrationResponse.from_payload({
            "code": 0,
            "message": "success",
            "data": {"api_key": {"key": "local-email-key"}},
        })
    assert caught.value.payload is None
    assert caught.value.__context__ is None
