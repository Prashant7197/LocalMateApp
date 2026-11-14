# ruff: noqa: E501
import asyncio
import os
from uuid import uuid4

import asyncpg
import pytest

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_POSTGRES_INTEGRATION") != "1",
    reason="set RUN_POSTGRES_INTEGRATION=1 to test inventory locking",
)


@pytest.mark.asyncio
async def test_atomic_nightly_inventory_has_one_winner() -> None:
    database_url = os.environ["DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://")
    schema = f"property_test_{uuid4().hex}"
    admin = await asyncpg.connect(database_url)
    await admin.execute(f'CREATE SCHEMA "{schema}"')
    await admin.execute(f'''CREATE TABLE "{schema}".calendar (
        inventory_id uuid NOT NULL, stay_date date NOT NULL, available integer NOT NULL,
        reserved integer NOT NULL DEFAULT 0, PRIMARY KEY(inventory_id,stay_date),
        CHECK(reserved BETWEEN 0 AND available))''')
    inventory_id = uuid4()
    await admin.execute(
        f"INSERT INTO \"{schema}\".calendar VALUES($1,'2030-01-01',1,0)", inventory_id
    )

    async def contender() -> bool:
        connection = await asyncpg.connect(database_url)
        try:
            result = await connection.execute(
                f'''UPDATE "{schema}".calendar SET reserved=reserved+1
                WHERE inventory_id=$1 AND stay_date='2030-01-01' AND reserved+1<=available''',
                inventory_id,
            )
            return result == "UPDATE 1"
        finally:
            await connection.close()

    try:
        winners = await asyncio.gather(contender(), contender())
        assert winners.count(True) == 1
    finally:
        await admin.execute(f'DROP SCHEMA "{schema}" CASCADE')
        await admin.close()
