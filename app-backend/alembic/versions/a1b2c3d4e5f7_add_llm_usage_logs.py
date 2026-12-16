"""新增大模型 Token 与 Prompt Caching 消耗流水表。"""

from alembic import op
import sqlalchemy as sa


revision = "a1b2c3d4e5f7"
down_revision = "f6a7b8c9d0e1"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "llm_usage_logs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.func.now()),
        sa.Column("task_type", sa.String(40), nullable=False),
        sa.Column("model", sa.String(200), nullable=False),
        sa.Column("session_id", sa.Integer(), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("cached_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("completion_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reasoning_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("is_stream", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("usage_source", sa.String(20), nullable=False, server_default="reported"),
        sqlite_autoincrement=True,
    )
    op.create_index("ix_llm_usage_logs_created_at", "llm_usage_logs", ["created_at"])
    op.create_index("ix_llm_usage_logs_task_type_created_at", "llm_usage_logs", ["task_type", "created_at"])
    op.create_index("ix_llm_usage_logs_model_created_at", "llm_usage_logs", ["model", "created_at"])


def downgrade():
    op.drop_index("ix_llm_usage_logs_model_created_at", table_name="llm_usage_logs")
    op.drop_index("ix_llm_usage_logs_task_type_created_at", table_name="llm_usage_logs")
    op.drop_index("ix_llm_usage_logs_created_at", table_name="llm_usage_logs")
    op.drop_table("llm_usage_logs")
