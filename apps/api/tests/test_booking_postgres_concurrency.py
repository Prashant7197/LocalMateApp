import asyncio
import os
from uuid import uuid4

import asyncpg
import pytest

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_INTEGRATION") != "1",
    reason="set RUN_POSTGRES_INTEGRATION=1 to exercise PostgreSQL exclusion constraints",
)


@pytest.mark.asyncio
async def test_concurrent_overlapping_holds_have_exactly_one_winner() -> None:
    database_url = os.environ["DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://")
    schema = f"booking_test_{uuid4().hex}"
    admin = await asyncpg.connect(database_url)
    await admin.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    await admin.execute(f'CREATE SCHEMA "{schema}"')
    await admin.execute(
        f'''CREATE TABLE "{schema}".blocks (
            id uuid PRIMARY KEY, guide_id uuid NOT NULL,
            starts_at timestamptz NOT NULL, ends_at timestamptz NOT NULL,
            active boolean NOT NULL DEFAULT true,
            EXCLUDE USING gist
              (guide_id WITH =, tstzrange(starts_at, ends_at, '[)') WITH &&)
              WHERE (active)
        )'''
    )
    guide_id = uuid4()

    async def contender(minutes: int) -> bool:
        connection = await asyncpg.connect(database_url)
        try:
            async with connection.transaction():
                await connection.execute(
                    "SELECT pg_advisory_xact_lock(hashtext($1))", str(guide_id)
                )
                await connection.execute(
                    f'''INSERT INTO "{schema}".blocks
                        (id, guide_id, starts_at, ends_at)
                        VALUES ($1, $2, '2030-01-01 10:00+00',
                                '2030-01-01 12:00+00'::timestamptz
                                + ($3 * interval '1 minute'))''',
                    uuid4(),
                    guide_id,
                    minutes,
                )
            return True
        except asyncpg.ExclusionViolationError:
            return False
        finally:
            await connection.close()

    try:
        winners = await asyncio.gather(contender(0), contender(15))
        assert winners.count(True) == 1
        assert winners.count(False) == 1
    finally:
        await admin.execute(f'DROP SCHEMA "{schema}" CASCADE')
        await admin.close()
