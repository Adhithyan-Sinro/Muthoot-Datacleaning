from muthoot_etl.config import ETLConfig
from muthoot_etl.db import create_db_engine, ensure_schema


def main() -> None:
    config = ETLConfig.from_env()
    engine = create_db_engine(config)
    ensure_schema(engine)
    print("All tables created or verified successfully.")


if __name__ == "__main__":
    main()

