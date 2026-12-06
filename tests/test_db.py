"""Database bring-up and the seeded fixture."""
import asyncio

import asyncpg
import pytest

from src import db


@pytest.fixture(scope="module")
def dsn():
    return db.ensure()


def _conn():
    return asyncpg.connect(user="postgres", host="127.0.0.1", port=db.PORT, database=db.DBNAME)


def test_seed_volume_and_range(dsn):
    async def go():
        conn = await _conn()
        try:
            n = await conn.fetchval("SELECT count(*) FROM prices")
            span = await conn.fetchrow("SELECT min(ts)::date AS a, max(ts)::date AS b FROM prices")
            return n, span["a"], span["b"]
        finally:
            await conn.close()
    n, a, b = asyncio.run(go())
    assert n == 5 * (90 * 24 + 1)          # 5 coins x 90 days hourly, inclusive
    assert (b - a).days == 90


def test_deterministic_top_mover_is_doge(dsn):
    """The seeded +35% DOGE pump must make DOGE the unambiguous 24h top mover."""
    async def go():
        conn = await _conn()
        try:
            return await conn.fetch(
                """
                WITH w AS (
                  SELECT symbol, price_usd, ts,
                         first_value(price_usd) OVER (PARTITION BY symbol ORDER BY ts DESC) AS last_p,
                         first_value(price_usd) OVER (PARTITION BY symbol ORDER BY ts ASC) AS first_p
                  FROM prices
                  WHERE ts >= (SELECT max(ts) FROM prices) - interval '24 hours')
                SELECT DISTINCT symbol, last_p / first_p AS g FROM w ORDER BY g DESC
                """)
        finally:
            await conn.close()
    rows = asyncio.run(go())
    assert rows[0]["symbol"] == "DOGE"
    assert rows[0]["g"] > 1.25                      # comfortably above the noise floor
    assert rows[0]["g"] - rows[1]["g"] > 0.15   # wide margin over the runner-up
