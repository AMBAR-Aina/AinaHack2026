from dataclasses import dataclass
from datetime import datetime, timedelta

import httpx
import jwt
from pydantic import BaseModel, Field, ValidationError

from .domain import StorageError

API_URL = "https://api.appstoreconnect.apple.com"
TIMEOUT = httpx.Timeout(10.0, connect=5.0)
HTTP_CLIENT = httpx.Client(base_url=API_URL, timeout=TIMEOUT)
TOKEN_LIFETIME = timedelta(minutes=10)
PAGE_LIMIT = 200
TESTER_ROLE = "MARKETING"
TESTER_LAST_NAME = "Tester"


@dataclass(frozen=True)
class AppStoreConnectConfig:
    key_id: str
    issuer_id: str
    private_key: str
    app_id: str
    internal_group_id: str


class UserAttributes(BaseModel):
    username: str
    last_name: str = Field(alias="lastName")
    roles: list[str]


class User(BaseModel):
    id: str
    attributes: UserAttributes


class UsersBody(BaseModel):
    data: list[User]


class InvitationAttributes(BaseModel):
    email: str
    last_name: str = Field(alias="lastName")
    roles: list[str]


class Invitation(BaseModel):
    id: str
    attributes: InvitationAttributes


class InvitationsBody(BaseModel):
    data: list[Invitation]


class BetaTesterAttributes(BaseModel):
    email: str | None


class BetaTester(BaseModel):
    attributes: BetaTesterAttributes


class BetaTestersBody(BaseModel):
    data: list[BetaTester]


def bearer_token(config: AppStoreConnectConfig, now: datetime) -> str:
    return jwt.encode(
        {
            "iss": config.issuer_id,
            "iat": int(now.timestamp()),
            "exp": int((now + TOKEN_LIFETIME).timestamp()),
            "aud": "appstoreconnect-v1",
        },
        config.private_key,
        algorithm="ES256",
        headers={"kid": config.key_id},
    )


def send(
    config: AppStoreConnectConfig,
    now: datetime,
    method: str,
    path: str,
    *,
    body: dict[str, object] | None = None,
) -> httpx.Response:
    headers = {"Authorization": f"Bearer {bearer_token(config, now)}"}
    try:
        response = HTTP_CLIENT.request(method, path, json=body, headers=headers)
    except httpx.HTTPError as error:
        raise StorageError("The App Store Connect request failed.") from error
    if response.is_error:
        raise StorageError(f"App Store Connect answered {response.status_code}: {response.text}")
    return response


def team_members(config: AppStoreConnectConfig, now: datetime) -> list[User]:
    response = send(config, now, "GET", f"/v1/users?limit={PAGE_LIMIT}")
    try:
        return UsersBody.model_validate_json(response.content).data
    except ValidationError as error:
        raise StorageError("App Store Connect returned invalid users.") from error


def invitations(config: AppStoreConnectConfig, now: datetime) -> list[Invitation]:
    response = send(config, now, "GET", f"/v1/userInvitations?limit={PAGE_LIMIT}")
    try:
        return InvitationsBody.model_validate_json(response.content).data
    except ValidationError as error:
        raise StorageError("App Store Connect returned invalid invitations.") from error


def is_invited_tester(attributes: UserAttributes | InvitationAttributes) -> bool:
    return attributes.roles == [TESTER_ROLE] and attributes.last_name == TESTER_LAST_NAME


def team_member_emails(config: AppStoreConnectConfig, now: datetime) -> frozenset[str]:
    return frozenset(user.attributes.username.lower() for user in team_members(config, now))


def tester_emails(config: AppStoreConnectConfig, now: datetime) -> frozenset[str]:
    return frozenset(
        user.attributes.username.lower()
        for user in team_members(config, now)
        if is_invited_tester(user.attributes)
    )


def invited_emails(config: AppStoreConnectConfig, now: datetime) -> frozenset[str]:
    return frozenset(invitation.attributes.email.lower() for invitation in invitations(config, now))


def internal_tester_emails(config: AppStoreConnectConfig, now: datetime) -> frozenset[str]:
    response = send(
        config,
        now,
        "GET",
        f"/v1/betaGroups/{config.internal_group_id}/betaTesters?limit={PAGE_LIMIT}",
    )
    try:
        body = BetaTestersBody.model_validate_json(response.content)
    except ValidationError as error:
        raise StorageError("App Store Connect returned invalid beta testers.") from error
    return frozenset(
        tester.attributes.email.lower()
        for tester in body.data
        if tester.attributes.email is not None
    )


def invite_to_team(config: AppStoreConnectConfig, now: datetime, email: str) -> None:
    normalized_email = email.lower()
    if normalized_email not in team_member_emails(config, now) | invited_emails(config, now):
        send(
            config,
            now,
            "POST",
            "/v1/userInvitations",
            body={
                "data": {
                    "type": "userInvitations",
                    "attributes": {
                        "email": normalized_email,
                        "firstName": normalized_email.split("@")[0],
                        "lastName": TESTER_LAST_NAME,
                        "roles": [TESTER_ROLE],
                        "allAppsVisible": False,
                        "provisioningAllowed": False,
                    },
                    "relationships": {
                        "visibleApps": {"data": [{"type": "apps", "id": config.app_id}]},
                    },
                },
            },
        )


def add_team_members_to_internal_group(config: AppStoreConnectConfig, now: datetime) -> None:
    for email in sorted(tester_emails(config, now) - internal_tester_emails(config, now)):
        send(
            config,
            now,
            "POST",
            "/v1/betaTesters",
            body={
                "data": {
                    "type": "betaTesters",
                    "attributes": {"email": email},
                    "relationships": {
                        "betaGroups": {
                            "data": [{"type": "betaGroups", "id": config.internal_group_id}],
                        },
                    },
                },
            },
        )


def remove_testers(config: AppStoreConnectConfig, now: datetime) -> int:
    users = [user for user in team_members(config, now) if is_invited_tester(user.attributes)]
    pending = [
        invitation
        for invitation in invitations(config, now)
        if is_invited_tester(invitation.attributes)
    ]
    for user in users:
        send(config, now, "DELETE", f"/v1/users/{user.id}")
    for invitation in pending:
        send(config, now, "DELETE", f"/v1/userInvitations/{invitation.id}")
    return len(users) + len(pending)
