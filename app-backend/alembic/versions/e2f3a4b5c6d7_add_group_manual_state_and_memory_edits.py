"""新增群聊候选手动状态校正与群内记忆手动编辑/软删除列。"""

from alembic import op
import sqlalchemy as sa

revision = "e2f3a4b5c6d7"
down_revision = "d1e2f3a4b5c6"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("group_round_candidates", sa.Column("role_state_manual_json", sa.Text(), nullable=True))
    op.add_column("group_recall_cards", sa.Column("manual_content", sa.Text(), nullable=True))
    op.add_column("group_recall_cards", sa.Column("deleted_at", sa.DateTime(), nullable=True))


def downgrade():
    op.drop_column("group_recall_cards", "deleted_at")
    op.drop_column("group_recall_cards", "manual_content")
    op.drop_column("group_round_candidates", "role_state_manual_json")
