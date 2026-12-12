from dataclasses import dataclass
from datetime import UTC, datetime

import httpx
from pydantic import BaseModel, ValidationError

from .domain import AuthenticationError, AuthSession, AuthUser, StorageError

TIMEOUT = httpx.Timeout(10.0, connect=5.0)
KEEPALIVE_EXPIRY_SECONDS = 60.0
HTTP_CLIENT = httpx.Client(
    timeout=TIMEOUT,
    limits=httpx.Limits(
        max_connections=20,
        max_keepalive_connections=10,
        keepalive_expiry=KEEPALIVE_EXPIRY_SECONDS,
    ),
)
REJECTED_STATUS_CODES = frozenset({400, 401, 403, 422})


@dataclass(frozen=True)
class SupabaseAuthConfig:
    url: str
    anon_key: str


class UserBody(BaseModel):
    id: str
    email: str


class SessionBody(BaseModel):
    access_token: str
    refresh_token: str
    expires_at: int
    user: UserBody


class RejectionBody(BaseModel):
    msg: str = ""
    error_description: str = ""


def auth_url(config: SupabaseAuthConfig, path: str) -> str:
    return f"{config.url.rstrip('/')}/auth/v1/{path}"


def google_sign_in_url(
    config: SupabaseAuthConfig, *, redirect_to: str, code_challenge: str | None
) -> str:
    query = httpx.QueryParams({"provider": "google", "redirect_to": redirect_to})
    if code_challenge:
        query = query.merge({"code_challenge": code_challenge, "code_challenge_method": "s256"})
    return f"{auth_url(config, 'authorize')}?{query}"


def send(request: httpx.Request) -> httpx.Response:
    try:
        response = HTTP_CLIENT.send(request)
    except httpx.HTTPError as error:
        raise StorageError("The Supabase Auth request failed.") from error
    if response.status_code in REJECTED_STATUS_CODES:
        try:
            rejection = RejectionBody.model_validate_json(response.content)
        except ValidationError as error:
            raise StorageError("Supabase Auth returned an invalid rejection.") from error
        raise AuthenticationError(rejection.msg or rejection.error_description)
    if response.is_error:
        raise StorageError(f"Supabase Auth answered {response.status_code}.")
    return response


def to_user(body: UserBody) -> AuthUser:
    return AuthUser(id=body.id, email=body.email)


def to_session(response: httpx.Response) -> AuthSession:
    try:
        body = SessionBody.model_validate_json(response.content)
    except ValidationError as error:
        raise StorageError("Supabase Auth returned an invalid session.") from error
    return AuthSession(
        access_token=body.access_token,
        refresh_token=body.refresh_token,
        expires_at=datetime.fromtimestamp(body.expires_at, UTC),
        user=to_user(body.user),
    )


def sign_up(config: SupabaseAuthConfig, *, email: str, password: str) -> None:
    send(
        httpx.Request(
            "POST",
            auth_url(config, "signup"),
            headers={"apikey": config.anon_key},
            json={"email": email, "password": password},
        )
    )


def sign_in(config: SupabaseAuthConfig, *, email: str, password: str) -> AuthSession:
    return to_session(
        send(
            httpx.Request(
                "POST",
                auth_url(config, "token"),
                params={"grant_type": "password"},
                headers={"apikey": config.anon_key},
                json={"email": email, "password": password},
            )
        )
    )


def refresh_session(config: SupabaseAuthConfig, *, refresh_token: str) -> AuthSession:
    return to_session(
        send(
            httpx.Request(
                "POST",
                auth_url(config, "token"),
                params={"grant_type": "refresh_token"},
                headers={"apikey": config.anon_key},
                json={"refresh_token": refresh_token},
            )
        )
    )


def exchange_code(config: SupabaseAuthConfig, *, auth_code: str, code_verifier: str) -> AuthSession:
    return to_session(
        send(
            httpx.Request(
                "POST",
                auth_url(config, "token"),
                params={"grant_type": "pkce"},
                headers={"apikey": config.anon_key},
                json={"auth_code": auth_code, "code_verifier": code_verifier},
            )
        )
    )


def get_user(config: SupabaseAuthConfig, *, access_token: str) -> AuthUser:
    response = send(
        httpx.Request(
            "GET",
            auth_url(config, "user"),
            headers={"apikey": config.anon_key, "Authorization": f"Bearer {access_token}"},
        )
    )
    try:
        return to_user(UserBody.model_validate_json(response.content))
    except ValidationError as error:
        raise StorageError("Supabase Auth returned an invalid user.") from error
