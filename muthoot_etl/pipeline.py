from __future__ import annotations

from .bank import clean_bank_data
from .config import ETLConfig
from .db import create_db_engine, ensure_schema, load_dataframe, refresh_tables
from .ledger import clean_ledger_data


LOAD_ORDER = ["bank_fact", "ledger_fact", "bank_balance", "ledger_balance"]


def run_pipeline(config: ETLConfig | None = None) -> dict[str, int]:
    config = config or ETLConfig.from_env()
    engine = create_db_engine(config)
    ensure_schema(engine)

    bank_fact, bank_balance = clean_bank_data(config.bank_dir)
    ledger_fact, ledger_balance = clean_ledger_data(config.ledger_dir)

    if config.load_mode == "refresh":
        refresh_tables(engine, LOAD_ORDER)

    return {
        "bank_fact": load_dataframe(engine, bank_fact, "bank_fact"),
        "ledger_fact": load_dataframe(engine, ledger_fact, "ledger_fact"),
        "bank_balance": load_dataframe(engine, bank_balance, "bank_balance"),
        "ledger_balance": load_dataframe(engine, ledger_balance, "ledger_balance"),
    }

