"""candidates 表新增校招简历编号字段

Revision ID: 005_candidate_no
Revises: 004_add_indexes
"""

import sqlalchemy as sa
from alembic import op

revision = "005_candidate_no"
down_revision = "004_add_indexes"


def upgrade():
    op.add_column("candidates", sa.Column("candidate_no", sa.String(50), nullable=True))
    op.create_index("ix_candidates_candidate_no", "candidates", ["candidate_no"])


def downgrade():
    op.drop_index("ix_candidates_candidate_no")
    op.drop_column("candidates", "candidate_no")
