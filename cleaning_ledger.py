from muthoot_etl.config import ETLConfig
from muthoot_etl.db import create_db_engine, ensure_schema, load_dataframe, refresh_tables
from muthoot_etl.ledger import clean_ledger_data


def main() -> None:
    config = ETLConfig.from_env()
    engine = create_db_engine(config)
    ensure_schema(engine)

    ledger_fact, ledger_balance = clean_ledger_data(config.ledger_dir)
    if config.load_mode == "refresh":
        refresh_tables(engine, ["ledger_fact", "ledger_balance"])

    fact_count = load_dataframe(engine, ledger_fact, "ledger_fact")
    balance_count = load_dataframe(engine, ledger_balance, "ledger_balance")
    print(f"ledger_fact: {fact_count} rows loaded")
    print(f"ledger_balance: {balance_count} rows loaded")


if __name__ == "__main__":
    main()

