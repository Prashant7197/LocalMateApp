from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends

from localmate.api.dependencies import CurrentUser, DbSession
from localmate.core.config import Settings, get_settings
from localmate.modules.notifications.models import PushDevice
from localmate.modules.notifications.schemas import (
    DeviceCreate,
    PreferenceResponse,
    PreferenceWrite,
)
from localmate.modules.notifications.service import NotificationService

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("/preferences", response_model=list[PreferenceResponse])
async def preferences(
    user: CurrentUser, session: DbSession, settings: Annotated[Settings, Depends(get_settings)]
) -> list[PreferenceResponse]:
    return [
        PreferenceResponse.model_validate(x, from_attributes=True)
        for x in await NotificationService(session, settings).preferences(user.id)
    ]


@router.put("/preferences/{event_type}", response_model=PreferenceResponse)
async def preference(
    event_type: str,
    body: PreferenceWrite,
    user: CurrentUser,
    session: DbSession,
    settings: Annotated[Settings, Depends(get_settings)],
) -> PreferenceResponse:
    body.event_type = event_type
    item = await NotificationService(session, settings).set_preference(user.id, body)
    return PreferenceResponse.model_validate(item, from_attributes=True)


@router.post("/devices", status_code=201)
async def device(body: DeviceCreate, user: CurrentUser, session: DbSession) -> dict[str, str]:
    item = PushDevice(
        user_id=user.id,
        provider=body.provider,
        token=body.token,
        active=True,
        created_at=datetime.now(UTC),
    )
    session.add(item)
    await session.flush()
    return {"id": str(item.id)}
