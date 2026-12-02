"""Requests and credentials for the public AnySearch registration endpoints."""

from datetime import datetime
from typing import Any, Self

from pydantic import AnyHttpUrl, Field, SecretStr, StrictInt

from .exceptions import ResponseValidationError
from .models import APIEnvelope, NonEmptyString, ResponseModel, StrictRequestModel


class EmailRegistrationRequest(StrictRequestModel):
    email: NonEmptyString


class BotRegistrationRequest(StrictRequestModel):
    challenge_id: NonEmptyString
    answer: NonEmptyString


class BotChallenge(ResponseModel):
    challenge_id: str
    problem: str
    expires_in: StrictInt
    hint: str | None = None
    answers_required: StrictInt | None = None


class BotChallengeResponse(APIEnvelope[BotChallenge]):
    data: BotChallenge


class RegistrationAPIKey(ResponseModel):
    key: SecretStr = Field(min_length=1)
    name: str
    id: str | None = None
    key_prefix: str | None = None
    rate_limit: StrictInt | None = None
    quota_limit: StrictInt | None = None
    created_at: datetime | None = None
    expires_at: datetime | None = None


class EmailRegistrationData(ResponseModel):
    username: str
    email: str
    api_key: RegistrationAPIKey
    login_url: AnyHttpUrl | None = None


class BotRegistrationData(ResponseModel):
    username: str
    password: SecretStr = Field(min_length=1)
    api_key: SecretStr = Field(min_length=1)
    expires_at: datetime | None = None


class _RegistrationResponse[DataT](APIEnvelope[DataT]):
    @classmethod
    def from_payload(cls, payload: Any) -> Self:
        try:
            return super().from_payload(payload)
        except ResponseValidationError as exc:
            # Both the raw body and Pydantic's exception may contain credentials.
            message = str(exc)
        raise ResponseValidationError(message)


class EmailRegistrationResponse(_RegistrationResponse[EmailRegistrationData]):
    data: EmailRegistrationData


class BotRegistrationResponse(_RegistrationResponse[BotRegistrationData]):
    data: BotRegistrationData
