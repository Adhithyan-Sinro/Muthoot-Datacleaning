from __future__ import annotations

from sqlalchemy import (
    BigInteger,
    Column,
    Date,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
)


metadata = MetaData()


bank_fact = Table(
    "bank_fact",
    metadata,
    Column("txn_seq", Integer, primary_key=True),
    Column("txn_date", Date, nullable=False),
    Column("value_date", Date),
    Column("cheque_no", String(50)),
    Column("particulars", String(255)),
    Column("cust_name", String(150)),
    Column("credit_amount", Numeric(15, 2)),
    Column("debit_amount", Numeric(15, 2)),
    Column("balance_amount", Numeric(15, 2)),
    Column("branch_code", String(20), nullable=False),
    Column("branch_name", String(100)),
    Column("acc_no", String(30), nullable=False),
    Column("txn_type", String(20)),
    Column("label", String(20)),
    Index("ix_bank_fact_txn_date", "txn_date"),
    Index("ix_bank_fact_acc_no", "acc_no"),
    Index("ix_bank_fact_branch_code", "branch_code"),
)


ledger_fact = Table(
    "ledger_fact",
    metadata,
    Column("txn_seq", BigInteger, primary_key=True),
    Column("txn_date", Date, nullable=False),
    Column("vh_no", Text),
    Column("type", Text),
    Column("cheque_no", Text),
    Column("cust_name", Text),
    Column("particulars", Text),
    Column("credit_amount", Numeric(15, 2)),
    Column("debit_amount", Numeric(15, 2)),
    Column("balance_amount", Numeric(15, 2)),
    Column("balance_type", Text),
    Column("branch_code", Text, nullable=False),
    Column("branch_name", Text),
    Column("acc_no", Text, nullable=False),
    Column("txn_type", Text),
    Column("label", Text),
    Index("ix_ledger_fact_txn_date", "txn_date"),
    Index("ix_ledger_fact_acc_no", "acc_no"),
    Index("ix_ledger_fact_branch_code", "branch_code"),
)


def _balance_columns(unique_constraint_name: str):
    return [
        Column("branch_code", String(20), nullable=False),
        Column("branch_name", String(100)),
        Column("acc_no", String(30), primary_key=True),
        Column("opening_balance", Numeric(15, 2)),
        Column("closing_balance", Numeric(15, 2)),
        Column("label", String(20)),
        UniqueConstraint("branch_code", "acc_no", name=unique_constraint_name),
    ]


bank_balance = Table(
    "bank_balance",
    metadata,
    *_balance_columns("uq_bank_balance_branch_acc"),
)

ledger_balance = Table(
    "ledger_balance",
    metadata,
    *_balance_columns("uq_ledger_balance_branch_acc"),
)
