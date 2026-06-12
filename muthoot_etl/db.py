from __future__ import annotations

from collections.abc import Iterable

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine, URL

from .config import ETLConfig
from .schema import metadata


def create_db_engine(config: ETLConfig) -> Engine:
    url = URL.create(
        drivername="postgresql+psycopg2",
        username=config.db_user,
        password=config.db_password,
        host=config.db_host,
        port=int(config.db_port),
        database=config.db_name,
    )
    return create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=10)


def ensure_schema(engine: Engine) -> None:
    metadata.create_all(engine)


def refresh_tables(engine: Engine, table_names: Iterable[str]) -> None:
    names = ", ".join(f'"{table_name}"' for table_name in table_names)
    if not names:
        return

    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE TABLE {names} RESTART IDENTITY"))


def load_dataframe(engine: Engine, df: pd.DataFrame, table_name: str) -> int:
    if df.empty:
        return 0

    load_df = df.copy()
    if "txn_seq" in load_df.columns:
        with engine.connect() as conn:
            current_max = conn.execute(
                text(f'SELECT COALESCE(MAX(txn_seq), 0) FROM "{table_name}"')
            ).scalar_one()
        load_df["txn_seq"] = load_df["txn_seq"] + int(current_max)

    load_df.to_sql(
        name=table_name,
        con=engine,
        if_exists="append",
        index=False,
        chunksize=1000,
        method="multi",
    )
    return len(df)
