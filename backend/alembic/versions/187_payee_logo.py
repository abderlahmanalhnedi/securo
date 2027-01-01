"""payees: the image a person picked for one, by the id of its file (issue #2772)

Revision ID: 187
Revises: 186
"""

import sqlalchemy as sa

from alembic import op

revision = "187"
down_revision = "186"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("payees", sa.Column("logo_id", sa.UUID(), nullable=True))


def downgrade() -> None:
    op.drop_column("payees", "logo_id")
