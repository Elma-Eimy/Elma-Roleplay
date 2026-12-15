"""新增群聊节奏档位 group_pacing 与旁观继续聊 user_mode。"""

from alembic import op
import sqlalchemy as sa

revision = "d1e2f3a4b5c6"
down_revision = "c0d1e2f3a4b5"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "sessions",
        sa.Column(
            "group_pacing",
            sa.String(20),
            sa.CheckConstraint("group_pacing IN ('concise', 'balanced', 'lively')", name="ck_sessions_group_pacing"),
            nullable=False,
            server_default="balanced",
        ),
    )
    op.add_column(
        "group_rounds",
        sa.Column(
            "user_mode",
            sa.String(20),
            sa.CheckConstraint("user_mode IN ('message', 'observe')", name="ck_group_round_user_mode"),
            nullable=False,
            server_default="message",
        ),
    )


def downgrade():
    op.drop_column("group_rounds", "user_mode")
    op.drop_column("sessions", "group_pacing")
