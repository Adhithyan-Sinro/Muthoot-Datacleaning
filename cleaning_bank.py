from muthoot_etl.bank import clean_bank_data
from muthoot_etl.config import ETLConfig
from muthoot_etl.db import create_db_engine, ensure_schema, load_dataframe, refresh_tables


def main() -> None:
    config = ETLConfig.from_env()
    engine = create_db_engine(config)
    ensure_schema(engine)

    bank_fact, bank_balance = clean_bank_data(config.bank_dir)
    if config.load_mode == "refresh":
        refresh_tables(engine, ["bank_fact", "bank_balance"])

    fact_count = load_dataframe(engine, bank_fact, "bank_fact")
    balance_count = load_dataframe(engine, bank_balance, "bank_balance")
    print(f"bank_fact: {fact_count} rows loaded")
    print(f"bank_balance: {balance_count} rows loaded")


if __name__ == "__main__":
    main()

