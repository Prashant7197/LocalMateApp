"""Operations shared by the CLI and the admin API."""

from __future__ import annotations

from typing import cast

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from localmate.core.config import Settings
from localmate.demo.cleanup import DELETE_ORDER, DemoCleanup
from localmate.demo.seed import DemoSeeder

# Friendly labels for the counts shown to people.
LABELS: dict[str, str] = {
    "destinations": "destinations",
    "destination_knowledge": "knowledge records",
    "destination_media": "destination photos and videos",
    "places": "attractions",
    "place_media": "attraction photos and videos",
    "guide_profiles": "guides",
    "properties": "stays",
    "property_media": "stay images",
    "experiences": "experiences",
    "cities": "cities",
    "place_categories": "place categories",
    "property_owner_profiles": "stay owners",
    "users": "demo accounts",
}


async def status(session: AsyncSession, settings: Settings) -> dict[str, object]:
    rows = await session.execute(
        text("SELECT entity_type, count(*) FROM demo_records GROUP BY entity_type")
    )
    counts = {str(table): int(cast(int, count)) for table, count in rows.all()}
    return {
        "environment": settings.environment,
        "seeding_allowed": settings.environment != "production",
        "counts": {LABELS.get(t, t): counts.get(t, 0) for t in DELETE_ORDER},
        "total": sum(counts.values()),
    }


async def seed(
    session: AsyncSession, settings: Settings, allow_staging: bool = False
) -> dict[str, object]:
    report = await DemoSeeder(session, settings).run(allow_staging)
    return {"created": report.created, "updated": report.updated}


async def cleanup(
    session: AsyncSession, execute: bool, detach_conversations: bool = False
) -> dict[str, object]:
    engine = DemoCleanup(session)
    linked = await engine.conversations_on_demo_destinations()
    detached = 0
    if detach_conversations:
        # Inside the same transaction: a dry run rolls this back too.
        detached = await engine.detach_conversations()
    plan = await engine.plan()
    result: dict[str, object] = {
        "plan": plan.summary(),
        "executed": False,
        "ai_conversations_linked_to_demo_destinations": linked,
        "ai_conversations_detached": detached,
    }
    if execute:
        result["deleted"] = await engine.execute(plan)
        result["executed"] = True
    return result
