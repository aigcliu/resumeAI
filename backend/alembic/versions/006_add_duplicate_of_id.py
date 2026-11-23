"""candidates 表新增疑似重复投递标记字段

Revision ID: 006_duplicate_of_id
Revises: 005_candidate_no
"""

import sqlalchemy as sa
from alembic import op

revision = "006_duplicate_of_id"
down_revision = "005_candidate_no"


def upgrade():
    op.add_column("candidates", sa.Column("duplicate_of_id", sa.Integer(), nullable=True))
    op.create_index("ix_candidates_duplicate_of_id", "candidates", ["duplicate_of_id"])
    with op.batch_alter_table("candidates") as batch_op:
        batch_op.create_foreign_key(
            "fk_candidates_duplicate_of_id", "candidates", ["duplicate_of_id"], ["id"]
        )


def downgrade():
    with op.batch_alter_table("candidates") as batch_op:
        batch_op.drop_constraint("fk_candidates_duplicate_of_id", type_="foreignkey")
    op.drop_index("ix_candidates_duplicate_of_id")
    op.drop_column("candidates", "duplicate_of_id")
