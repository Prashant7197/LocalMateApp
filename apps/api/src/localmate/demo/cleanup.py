"""Safe removal of demo data.

Only rows registered in ``demo_records`` are ever deleted. Before deleting, the
planner reads PostgreSQL's catalogue for every foreign key that references each
demo table. A demo row is deletable only when every referencing row is either

* itself demo data that is also being deleted, or
* a child row owned by that demo row (its media, roles, city links, …).

Any other reference — a real user's saved place, booking, review, AI
conversation, a real guide linked to a demo city — keeps the demo row in place
and is reported, so cascading deletes can never remove real records. The
analysis repeats until stable, because keeping one row can keep its parents.
Deletion runs in a single transaction.
"""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import dataclass, field
from typing import cast
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

# Child-to-parent order: rows are deleted top to bottom.
DELETE_ORDER: tuple[str, ...] = (
    "place_media",
    "destination_media",
    "destination_knowledge",
    "property_media",
    "experiences",
    "places",
    "properties",
    "property_owner_profiles",
    "guide_profiles",
    "destinations",
    "cities",
    "place_categories",
    "users",
)

# (table, column) pairs whose rows belong to the referenced demo row and are
# removed with it by ON DELETE CASCADE.
OWNED_CHILDREN: frozenset[tuple[str, str]] = frozenset(
    {
        ("place_media", "place_id"),
        ("destination_media", "destination_id"),
        ("destination_knowledge", "destination_id"),
        ("property_media", "property_id"),
        ("experience_media", "experience_id"),
        ("guide_cities", "guide_id"),
        ("guide_service_areas", "guide_id"),
        ("user_roles", "user_id"),
        ("traveller_profiles", "user_id"),
    }
)

# Registered child rows and the parent they belong to (child table → (fk column, parent)).
OWNED_REGISTERED_CHILDREN: dict[str, tuple[str, str]] = {
    "place_media": ("place_id", "places"),
    "destination_media": ("destination_id", "destinations"),
    "destination_knowledge": ("destination_id", "destinations"),
    "property_media": ("property_id", "properties"),
}


@dataclass
class Blocker:
    table: str
    entity_id: UUID
    reasons: list[str]


@dataclass
class CleanupPlan:
    deletable: dict[str, set[UUID]] = field(default_factory=lambda: defaultdict(set))
    blocked: list[Blocker] = field(default_factory=list)
    stale: dict[str, set[UUID]] = field(default_factory=lambda: defaultdict(set))
    unknown_types: list[str] = field(default_factory=list)

    def summary(self) -> dict[str, object]:
        return {
            "deletable": {t: len(ids) for t, ids in self.deletable.items() if ids},
            "blocked": [
                {"table": b.table, "id": str(b.entity_id), "reasons": b.reasons}
                for b in self.blocked
            ],
            "stale_registry_entries": {t: len(ids) for t, ids in self.stale.items() if ids},
            "unknown_types": self.unknown_types,
        }


class DemoCleanup:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def registry(self) -> dict[str, set[UUID]]:
        rows = await self.session.execute(text("SELECT entity_type, entity_id FROM demo_records"))
        result: dict[str, set[UUID]] = defaultdict(set)
        for table, entity_id in rows.all():
            result[cast(str, table)].add(cast(UUID, entity_id))
        return result

    async def plan(self) -> CleanupPlan:
        plan = CleanupPlan()
        registered = await self.registry()
        candidates: dict[str, set[UUID]] = defaultdict(set)
        for table, ids in registered.items():
            if table not in DELETE_ORDER:
                plan.unknown_types.append(table)
                continue
            existing = await self._existing(table, ids)
            candidates[table] = existing
            plan.stale[table] = ids - existing

        references = {table: await self._references(table) for table in candidates}
        has_id: dict[str, bool] = {}
        reasons: dict[tuple[str, UUID], list[str]] = defaultdict(list)

        registered_ids = {entity for ids in registered.values() for entity in ids}
        changed = True
        while changed:
            changed = False
            all_ids = {entity for ids in candidates.values() for entity in ids}
            for table, ids in candidates.items():
                if not ids:
                    continue
                for ref_table, ref_column in references[table]:
                    if (ref_table, ref_column) in OWNED_CHILDREN:
                        continue
                    if ref_table not in has_id:
                        has_id[ref_table] = await self._has_id(ref_table)
                    for referenced, real, kept in await self._external_refs(
                        ref_table,
                        ref_column,
                        ids,
                        candidates,
                        all_ids,
                        registered_ids,
                        has_id[ref_table],
                    ):
                        if referenced in ids:
                            ids.discard(referenced)
                            parts = []
                            if real:
                                parts.append(f"{real} real (non-demo) row(s)")
                            if kept:
                                parts.append(f"{kept} demo row(s) that are themselves kept")
                            reasons[(table, referenced)].append(
                                f"referenced by {' and '.join(parts)} in {ref_table}.{ref_column}"
                            )
                            changed = True

        # Owned media/knowledge stay with a parent that is being kept, so kept records
        # remain complete instead of losing their images or travel information.
        for child, (column, parent) in OWNED_REGISTERED_CHILDREN.items():
            ids = candidates.get(child, set())
            if not ids:
                continue
            kept_parents = registered.get(parent, set()) - candidates.get(parent, set())
            if not kept_parents:
                continue
            rows = await self.session.execute(
                text(f'SELECT id, "{column}" FROM "{child}" WHERE id = ANY(:ids)'),
                {"ids": list(ids)},
            )
            for row_id, parent_id in rows.all():
                if parent_id in kept_parents:
                    ids.discard(cast(UUID, row_id))
                    reasons[(child, cast(UUID, row_id))].append(
                        f"kept with its parent {parent} {parent_id}"
                    )

        for table, ids in candidates.items():
            plan.deletable[table] = set(ids)
        for (table, entity_id), why in reasons.items():
            plan.blocked.append(Blocker(table, entity_id, why))
        return plan

    async def conversations_on_demo_destinations(self) -> int:
        return int(
            await self.session.scalar(
                text(
                    "SELECT count(*) FROM ai_conversations WHERE destination_id IN "
                    "(SELECT entity_id FROM demo_records WHERE entity_type = 'destinations')"
                )
            )
            or 0
        )

    async def detach_conversations(self) -> int:
        """Opt-in: keep users' AI conversations but clear their link to demo destinations."""
        result = await self.session.execute(
            text(
                "UPDATE ai_conversations SET destination_id = NULL WHERE destination_id IN "
                "(SELECT entity_id FROM demo_records WHERE entity_type = 'destinations')"
            )
        )
        return result.rowcount or 0  # type: ignore[attr-defined]

    async def execute(self, plan: CleanupPlan) -> dict[str, int]:
        """Delete the plan's deletable rows. Caller commits; any error rolls back."""
        deleted: dict[str, int] = {}
        for table in DELETE_ORDER:
            ids = list(plan.deletable.get(table, ()))
            if not ids:
                continue
            result = await self.session.execute(
                text(f'DELETE FROM "{table}" WHERE id = ANY(:ids)'), {"ids": ids}
            )
            deleted[table] = result.rowcount or 0  # type: ignore[attr-defined]
            await self.session.execute(
                text("DELETE FROM demo_records WHERE entity_type = :t AND entity_id = ANY(:ids)"),
                {"t": table, "ids": ids},
            )
        for table, stale_ids in plan.stale.items():
            if stale_ids:
                await self.session.execute(
                    text(
                        "DELETE FROM demo_records WHERE entity_type = :t AND entity_id = ANY(:ids)"
                    ),
                    {"t": table, "ids": list(stale_ids)},
                )
        return deleted

    # --------------------------------------------------------------- catalog

    async def _existing(self, table: str, ids: set[UUID]) -> set[UUID]:
        rows = await self.session.scalars(
            text(f'SELECT id FROM "{table}" WHERE id = ANY(:ids)'), {"ids": list(ids)}
        )
        return set(rows)

    async def _references(self, table: str) -> list[tuple[str, str]]:
        rows = await self.session.execute(
            text(
                """
                SELECT referencing.relname, attribute.attname
                FROM pg_constraint constraint_
                JOIN pg_class referencing ON referencing.oid = constraint_.conrelid
                JOIN pg_namespace ns ON ns.oid = referencing.relnamespace
                JOIN pg_attribute attribute
                  ON attribute.attrelid = constraint_.conrelid
                 AND attribute.attnum = constraint_.conkey[1]
                WHERE constraint_.contype = 'f'
                  AND constraint_.confrelid = CAST(:table AS regclass)
                  AND array_length(constraint_.conkey, 1) = 1
                  AND ns.nspname = current_schema()
                  AND NOT referencing.relispartition
                """
            ),
            {"table": table},
        )
        return [(cast(str, ref_table), cast(str, column)) for ref_table, column in rows.all()]

    async def _has_id(self, table: str) -> bool:
        return bool(
            await self.session.scalar(
                text(
                    "SELECT 1 FROM information_schema.columns WHERE table_schema = "
                    "current_schema() AND table_name = :t AND column_name = 'id'"
                ),
                {"t": table},
            )
        )

    async def _external_refs(
        self,
        ref_table: str,
        ref_column: str,
        ids: set[UUID],
        candidates: dict[str, set[UUID]],
        all_ids: set[UUID],
        registered_ids: set[UUID],
        has_id: bool,
    ) -> list[tuple[UUID, int, int]]:
        """Return (referenced demo id, real refs, kept-demo refs) for rows not being deleted."""
        if has_id:
            rows = await self.session.execute(
                text(
                    f'SELECT "{ref_column}", id FROM "{ref_table}" WHERE "{ref_column}" = ANY(:ids)'
                ),
                {"ids": list(ids)},
            )
            own = candidates.get(ref_table, set())
            real: dict[UUID, int] = defaultdict(int)
            kept: dict[UUID, int] = defaultdict(int)
            for referenced, row_id in rows.all():
                if row_id in own:
                    continue
                bucket = kept if row_id in registered_ids else real
                bucket[cast(UUID, referenced)] += 1
            return [(key, real[key], kept[key]) for key in set(real) | set(kept)]
        # Link tables without an id: acceptable only if the row's other side is demo data.
        rows = await self.session.execute(
            text(
                f'SELECT "{ref_column}", row_to_json(t)::text FROM "{ref_table}" t '
                f'WHERE "{ref_column}" = ANY(:ids)'
            ),
            {"ids": list(ids)},
        )
        counts: dict[UUID, int] = defaultdict(int)
        demo_values = {str(value) for value in all_ids}
        for referenced, payload in rows.all():
            values = json.loads(cast(str, payload))
            others = {str(v) for k, v in values.items() if k != ref_column and v is not None}
            if not others & demo_values:
                counts[cast(UUID, referenced)] += 1
        return [(key, count, 0) for key, count in counts.items()]
