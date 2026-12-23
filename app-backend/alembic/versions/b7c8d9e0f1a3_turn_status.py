"""保存单聊候选共享的回合起点。"""
from alembic import op
import sqlalchemy as sa

revision = "b7c8d9e0f1a3"
down_revision = "a1b2c3d4e5f7"


def upgrade():
    op.add_column("chat_messages", sa.Column("turn_status", sa.JSON(), nullable=True))


def downgrade():
    if op.get_bind().execute(sa.text("SELECT 1 FROM chat_messages WHERE turn_status IS NOT NULL LIMIT 1")).first():
        raise RuntimeError("已有回合状态快照，不能无损降级")
    op.drop_column("chat_messages", "turn_status")
