"""放宽群聊成员槽位上限，并新增暂离静音与软退场列。"""

from alembic import op
import sqlalchemy as sa

revision = "f6a7b8c9d0e1"
down_revision = "e2f3a4b5c6d7"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("session_personas", recreate="always") as batch:
        batch.drop_constraint("ck_personas_member_slot", type_="check")
        batch.add_column(sa.Column("is_muted", sa.Boolean(), nullable=False, server_default="0"))
        batch.add_column(sa.Column("left_at", sa.DateTime(), nullable=True))
        batch.create_check_constraint("ck_personas_member_slot", "member_slot >= 0")
        batch.create_check_constraint(
            "ck_personas_single_active",
            "member_slot > 0 OR (is_muted = 0 AND left_at IS NULL)",
        )


def downgrade():
    connection = op.get_bind()
    if connection.execute(
        sa.text(
            "SELECT 1 FROM session_personas "
            "WHERE member_slot > 3 OR is_muted != 0 OR left_at IS NOT NULL LIMIT 1"
        )
    ).first():
        raise RuntimeError("存在扩容成员、暂离或退场状态数据，拒绝降级")
    with op.batch_alter_table("session_personas", recreate="always") as batch:
        batch.drop_constraint("ck_personas_single_active", type_="check")
        batch.drop_constraint("ck_personas_member_slot", type_="check")
        batch.drop_column("left_at")
        batch.drop_column("is_muted")
        batch.create_check_constraint("ck_personas_member_slot", "member_slot BETWEEN 0 AND 3")
