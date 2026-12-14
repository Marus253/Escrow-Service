"""Align existing escrow data with the MVP contract."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002_mvp_contract"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        raise RuntimeError("The MVP schema migration requires PostgreSQL")

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM users u
                WHERE u.role = 'USER'
                  AND EXISTS (
                      SELECT 1 FROM transactions t WHERE t.buyer_id = u.id
                  )
                  AND EXISTS (
                      SELECT 1 FROM transactions t WHERE t.seller_id = u.id
                  )
            ) THEN
                RAISE EXCEPTION
                    'A user is both buyer and seller; classify and migrate these accounts manually';
            END IF;
        END
        $$;
        """
    )

    op.drop_constraint("ck_users_role", "users", type_="check")
    op.drop_constraint("ck_transactions_status", "transactions", type_="check")

    op.execute(
        """
        UPDATE users u
        SET role = CASE
            WHEN u.role = 'MEDIATOR' THEN 'ADMIN'
            WHEN u.role = 'USER' AND EXISTS (
                SELECT 1 FROM transactions t WHERE t.seller_id = u.id
            ) THEN 'SELLER'
            WHEN u.role = 'USER' THEN 'BUYER'
            ELSE u.role
        END
        """
    )
    op.execute(
        """
        UPDATE transactions t
        SET status = 'CANCELLED'
        WHERE t.status = 'REFUNDED'
          AND EXISTS (
              SELECT 1 FROM logs l
              WHERE l.transaction_id = t.id
                AND l.action = 'TRANSACTION_CANCELLED_UNFUNDED'
          )
        """
    )

    op.alter_column(
        "balances",
        "available_amount",
        type_=sa.BigInteger(),
        postgresql_using="ROUND(available_amount * 100)::BIGINT",
    )
    op.alter_column(
        "balances",
        "locked_amount",
        type_=sa.BigInteger(),
        postgresql_using="ROUND(locked_amount * 100)::BIGINT",
    )
    op.alter_column("balances", "available_amount", new_column_name="available_minor")
    op.alter_column("balances", "locked_amount", new_column_name="locked_minor")

    op.alter_column(
        "transactions",
        "amount",
        type_=sa.BigInteger(),
        postgresql_using="ROUND(amount * 100)::BIGINT",
    )
    op.alter_column("transactions", "amount", new_column_name="amount_minor")

    op.add_column("transactions", sa.Column("delivery_reference", sa.String(255)))
    op.add_column("transactions", sa.Column("delivery_proof", sa.Text()))
    op.add_column("transactions", sa.Column("dispute_reason", sa.Text()))
    op.add_column("transactions", sa.Column("resolution_reason", sa.Text()))
    op.execute(
        """
        UPDATE transactions
        SET dispute_reason = 'Legacy dispute: the original reason was not recorded'
        WHERE status = 'DISPUTED'
        """
    )

    op.create_check_constraint(
        "ck_users_role",
        "users",
        "role IN ('BUYER', 'SELLER', 'ADMIN')",
    )
    op.alter_column(
        "users",
        "role",
        existing_type=sa.String(length=20),
        server_default="BUYER",
    )
    op.create_check_constraint(
        "ck_transactions_status",
        "transactions",
        "status IN ('CREATED', 'FUNDED', 'DELIVERED', 'DISPUTED', "
        "'RELEASED', 'REFUNDED', 'CANCELLED')",
    )

    op.rename_table("logs", "audit_logs")
    op.execute("ALTER INDEX idx_logs_tx RENAME TO idx_audit_logs_tx")

    op.create_table(
        "idempotency_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=255), nullable=False),
        sa.Column("request_hash", sa.String(length=64), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=False),
        sa.Column(
            "response_body",
            postgresql.JSONB(),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.UniqueConstraint("user_id", "key", name="uq_idempotency_user_key"),
    )
    op.create_index(
        "idx_idempotency_created",
        "idempotency_records",
        ["created_at"],
    )


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        raise RuntimeError("The MVP schema migration requires PostgreSQL")

    op.drop_index("idx_idempotency_created", table_name="idempotency_records")
    op.drop_table("idempotency_records")
    op.execute("ALTER INDEX idx_audit_logs_tx RENAME TO idx_logs_tx")
    op.rename_table("audit_logs", "logs")

    op.drop_constraint("ck_transactions_status", "transactions", type_="check")
    op.drop_constraint("ck_users_role", "users", type_="check")
    op.drop_column("transactions", "resolution_reason")
    op.drop_column("transactions", "dispute_reason")
    op.drop_column("transactions", "delivery_proof")
    op.drop_column("transactions", "delivery_reference")

    op.alter_column("transactions", "amount_minor", new_column_name="amount")
    op.alter_column(
        "transactions",
        "amount",
        type_=sa.Numeric(15, 2),
        postgresql_using="amount::NUMERIC / 100",
    )
    op.alter_column("balances", "available_minor", new_column_name="available_amount")
    op.alter_column("balances", "locked_minor", new_column_name="locked_amount")
    op.alter_column(
        "balances",
        "available_amount",
        type_=sa.Numeric(15, 2),
        postgresql_using="available_amount::NUMERIC / 100",
    )
    op.alter_column(
        "balances",
        "locked_amount",
        type_=sa.Numeric(15, 2),
        postgresql_using="locked_amount::NUMERIC / 100",
    )
    op.execute("UPDATE transactions SET status = 'REFUNDED' WHERE status = 'CANCELLED'")
    op.execute("UPDATE users SET role = 'USER' WHERE role IN ('BUYER', 'SELLER')")
    op.execute("UPDATE transactions SET status = 'FUNDED' WHERE status = 'DELIVERED'")
    op.alter_column(
        "users",
        "role",
        existing_type=sa.String(length=20),
        server_default="USER",
    )
    op.create_check_constraint(
        "ck_users_role",
        "users",
        "role IN ('USER', 'MEDIATOR', 'ADMIN')",
    )
    op.create_check_constraint(
        "ck_transactions_status",
        "transactions",
        "status IN ('CREATED', 'FUNDED', 'DISPUTED', 'RELEASED', 'REFUNDED')",
    )
