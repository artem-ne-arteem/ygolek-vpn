from contextlib import asynccontextmanager

from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from bot.config import Config
from bot.db.models import Base

_engine = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None


async def init_db(config: Config) -> None:
    global _engine, _sessionmaker
    # Neon закрывает простаивающие соединения (засыпает без нагрузки), и пул
    # отдавал уже мёртвое — «connection is closed». pre_ping проверяет
    # соединение перед выдачей, recycle не держит их дольше 5 минут.
    _engine = create_async_engine(config.database_url, pool_pre_ping=True, pool_recycle=300)
    _sessionmaker = async_sessionmaker(_engine, expire_on_commit=False)

    async with _engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        await conn.run_sync(_add_missing_columns)


# create_all() не трогает уже существующие таблицы, поэтому новые колонки
# добираем руками. Работает и на SQLite, и на Postgres.
_NEW_COLUMNS = {
    "users": {
        "extra_devices": "INTEGER NOT NULL DEFAULT 0",
        "extra_devices_until": "TIMESTAMP NULL",
        "subscription_url": "VARCHAR(1024) NULL",
        "referred_by": "INTEGER NULL",
        "referral_counted": "BOOLEAN NOT NULL DEFAULT false",
        "referral_friends": "INTEGER NOT NULL DEFAULT 0",
        "referral_rewards": "INTEGER NOT NULL DEFAULT 0",
    },
    "subscriptions": {
        "reminder_3d_sent": "BOOLEAN NOT NULL DEFAULT false",
        "expired_notified": "BOOLEAN NOT NULL DEFAULT false",
    },
}


def _add_missing_columns(sync_conn) -> None:
    inspector = inspect(sync_conn)
    for table, columns in _NEW_COLUMNS.items():
        existing = {col["name"] for col in inspector.get_columns(table)}
        for name, ddl in columns.items():
            if name not in existing:
                sync_conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


@asynccontextmanager
async def get_session():
    if _sessionmaker is None:
        raise RuntimeError("init_db() must be called before get_session()")
    async with _sessionmaker() as session:
        yield session
