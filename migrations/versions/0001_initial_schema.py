"""Create the initial escrow schema."""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("full_name", sa.String(length=150), nullable=False),
        sa.Column("role", sa.String(length=20), server_default="USER", nullable=False),
        sa.Column("phone", sa.String(length=30), nullable=False),
        sa.Column("email", sa.String(length=150), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "role IN ('USER', 'MEDIATOR', 'ADMIN')",
            name="ck_users_role",
        ),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.UniqueConstraint("phone", name="uq_users_phone"),
    )

    op.create_table(
        "balances",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column(
            "available_amount",
            sa.Numeric(15, 2),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "locked_amount",
            sa.Numeric(15, 2),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "currency IN ('USD', 'CDF')",
            name="ck_balances_currency",
        ),
        sa.CheckConstraint(
            "available_amount >= 0",
            name="ck_balances_available_nonnegative",
        ),
        sa.CheckConstraint(
            "locked_amount >= 0",
            name="ck_balances_locked_nonnegative",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.UniqueConstraint(
            "user_id",
            "currency",
            name="uq_balances_user_currency",
        ),
    )

    op.create_table(
        "transactions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("buyer_id", sa.Integer(), nullable=False),
        sa.Column("seller_id", sa.Integer(), nullable=False),
        sa.Column("mediator_id", sa.Integer(), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("amount", sa.Numeric(15, 2), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="CREATED", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "buyer_id <> seller_id",
            name="ck_transactions_distinct_actors",
        ),
        sa.CheckConstraint(
            "mediator_id IS NULL OR (mediator_id <> buyer_id AND mediator_id <> seller_id)",
            name="ck_transactions_neutral_mediator",
        ),
        sa.CheckConstraint(
            "currency IN ('USD', 'CDF')",
            name="ck_transactions_currency",
        ),
        sa.CheckConstraint(
            "amount > 0",
            name="ck_transactions_amount_positive",
        ),
        sa.CheckConstraint(
            "status IN ('CREATED', 'FUNDED', 'DISPUTED', 'RELEASED', 'REFUNDED')",
            name="ck_transactions_status",
        ),
        sa.ForeignKeyConstraint(["buyer_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["seller_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["mediator_id"], ["users.id"]),
    )
    op.create_index("idx_tx_buyer", "transactions", ["buyer_id", "status"])
    op.create_index("idx_tx_seller", "transactions", ["seller_id", "status"])
    op.create_index(
        "idx_tx_mediator",
        "transactions",
        ["mediator_id"],
        postgresql_where=sa.text("mediator_id IS NOT NULL"),
    )

    op.create_table(
        "logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("action", sa.String(length=50), nullable=False),
        sa.Column(
            "details",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=False,
        ),
        sa.Column("balance_id", sa.Integer(), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("transaction_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("CURRENT_TIMESTAMP"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["balance_id"],
            ["balances.id"],
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(
            ["transaction_id"],
            ["transactions.id"],
            ondelete="SET NULL",
        ),
    )
    op.create_index("idx_logs_tx", "logs", ["transaction_id"])


def downgrade() -> None:
    op.drop_index("idx_logs_tx", table_name="logs")
    op.drop_table("logs")
    op.drop_index("idx_tx_mediator", table_name="transactions")
    op.drop_index("idx_tx_seller", table_name="transactions")
    op.drop_index("idx_tx_buyer", table_name="transactions")
    op.drop_table("transactions")
    op.drop_table("balances")
    op.drop_table("users")
