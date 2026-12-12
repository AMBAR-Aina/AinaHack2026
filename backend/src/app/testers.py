import sys
from datetime import UTC, datetime
from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from .app_store_connect import (
    AppStoreConnectConfig,
    add_team_members_to_internal_group,
    invite_to_team,
    remove_testers,
)
from .db import (
    SupabaseConfig,
    list_pending_tester_requests,
    set_tester_request_status,
)
from .domain import TesterRequestStatus

FALS_APP_ID = "6846203537"
INTERNAL_TESTER_GROUP_ID = "1beacd5d-15f4-4a77-9a77-13a125b156ab"


class TesterSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(".env", ".env.local"), extra="ignore")

    supabase_url: str
    supabase_service_role_key: SecretStr
    app_store_connect_key_id: str
    app_store_connect_issuer_id: str
    app_store_connect_private_key_path: Path


def approve_pending_requests(supabase: SupabaseConfig, apple: AppStoreConnectConfig) -> None:
    for request in list_pending_tester_requests(supabase):
        prompt = f"{request.email}  {request.requested_at:%d %b %H:%M}  approve? [y/n] "
        answer = input(prompt).strip().lower()
        if answer == "y":
            invite_to_team(apple, datetime.now(UTC), request.email)
            set_tester_request_status(
                supabase, email=request.email, status=TesterRequestStatus.INVITED
            )
        elif answer == "n":
            set_tester_request_status(
                supabase, email=request.email, status=TesterRequestStatus.REJECTED
            )
    add_team_members_to_internal_group(apple, datetime.now(UTC))


def main() -> None:
    settings = TesterSettings()
    apple = AppStoreConnectConfig(
        key_id=settings.app_store_connect_key_id,
        issuer_id=settings.app_store_connect_issuer_id,
        private_key=settings.app_store_connect_private_key_path.read_text(),
        app_id=FALS_APP_ID,
        internal_group_id=INTERNAL_TESTER_GROUP_ID,
    )
    if sys.argv[1:] == ["remove"]:
        sys.stdout.write(f"Removed {remove_testers(apple, datetime.now(UTC))} testers.\n")
    else:
        supabase = SupabaseConfig(
            url=settings.supabase_url,
            service_role_key=settings.supabase_service_role_key.get_secret_value(),
            anon_key="",
        )
        approve_pending_requests(supabase, apple)


if __name__ == "__main__":
    main()
