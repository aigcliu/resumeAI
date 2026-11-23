"""candidates 表新增手机号/邮箱字段，用于精确查重

Revision ID: 007_phone_email
Revises: 006_duplicate_of_id
"""

import sqlalchemy as sa
from alembic import op

revision = "007_phone_email"
down_revision = "006_duplicate_of_id"


def upgrade():
    op.add_column("candidates", sa.Column("phone", sa.String(20), nullable=True))
    op.add_column("candidates", sa.Column("email", sa.String(100), nullable=True))
    op.create_index("ix_candidates_phone", "candidates", ["phone"])
    op.create_index("ix_candidates_email", "candidates", ["email"])


def downgrade():
    op.drop_index("ix_candidates_phone")
    op.drop_index("ix_candidates_email")
    op.drop_column("candidates", "phone")
    op.drop_column("candidates", "email")
