# Muthoot Data Cleaning ETL

This project cleans Muthoot bank and ledger Excel files, creates PostgreSQL tables, and loads the cleaned data directly from pandas dataframes.

## Structure

```text
.
├── muthoot_etl/
│   ├── __main__.py       # Run the full ETL: python -m muthoot_etl
│   ├── bank.py           # Bank Excel cleaning
│   ├── ledger.py         # Ledger Excel cleaning
│   ├── cleaning.py       # Shared cleaning helpers
│   ├── config.py         # .env loading and validation
│   ├── db.py             # Engine, schema creation, table loading
│   └── schema.py         # SQLAlchemy table definitions
├── cleaning_bank.py      # Compatibility wrapper for bank-only load
├── cleaning_ledger.py    # Compatibility wrapper for ledger-only load
├── db_table_creation.py  # Compatibility wrapper for schema creation
└── requirements.txt
```

## Run

Install dependencies:

```powershell
pip install -r requirements.txt
```

Create or verify database tables:

```powershell
python db_table_creation.py
```

Run the full pipeline:

```powershell
python -m muthoot_etl
```

Run only one side:

```powershell
python cleaning_bank.py
python cleaning_ledger.py
```

## Configuration

The project reads these values from `.env`:

```text
bank_dir=
ledger_dir=
DB_HOST=
DB_PORT=
DB_NAME=
DB_USER=
DB_PASSWORD=
LOAD_MODE=refresh
```

`LOAD_MODE=refresh` is the default. It truncates target tables with `RESTART IDENTITY`, then appends cleaned rows. This preserves schemas, indexes, constraints, and table permissions.

`LOAD_MODE=append` only appends rows. For fact tables, `txn_seq` is offset from the current maximum value in the target table to avoid primary-key collisions. Use append for incremental loads after you add deduplication or source-file tracking.

`txn_seq` is assigned from source-order fields captured while reading each Excel file: file order plus the physical row number inside that file. It does not use `txn_date`, because one file can contain many transactions on the same date. PostgreSQL tables do not guarantee read order, so always query facts with an explicit sort:

```sql
SELECT *
FROM bank_fact
ORDER BY branch_code, acc_no, txn_seq;

SELECT *
FROM ledger_fact
ORDER BY branch_code, acc_no, txn_seq;
```

## Flow

```mermaid
flowchart TD
    ENV[".env"] --> CFG["ETLConfig"]
    CFG --> DB["PostgreSQL engine"]
    Schema["schema.py"] --> Create["metadata.create_all"]
    DB --> Create

    BankXLS["Bank Excel files"] --> BankClean["bank.py<br/>extract metadata<br/>detect header per file<br/>map columns by aliases<br/>derive txn_type, cust_name, txn_seq"]
    LedgerXLS["Ledger Excel files"] --> LedgerClean["ledger.py<br/>extract metadata<br/>detect header per file<br/>map columns by aliases<br/>parse balance Cr/Dr<br/>derive txn_type, txn_seq"]

    BankClean --> BankFact["bank_fact dataframe"]
    BankClean --> BankBal["bank_balance dataframe"]
    LedgerClean --> LedgerFact["ledger_fact dataframe<br/>matches supplied ledger schema"]
    LedgerClean --> LedgerBal["ledger_balance dataframe"]

    BankFact --> Load["db.py load_dataframe<br/>if_exists='append'"]
    LedgerFact --> Load
    BankBal --> Load
    LedgerBal --> Load
    Load --> PG["PostgreSQL tables"]
```

## Column Safety

Column names are no longer assigned by fixed positions. Each file is handled separately:

1. Detect the row that looks like the transaction header.
2. Normalize header names.
3. Map known aliases such as `Date`, `Credit`, `Debit`, `Balance`, `Chq No`, and `VHNo`.
4. Validate required columns before loading.

If a source format changes, the run fails with a clear missing-column error instead of silently renaming the wrong column.
