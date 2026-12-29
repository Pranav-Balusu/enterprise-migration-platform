"""Create projects and ir_artifacts."""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def _timestamp(name: str) -> sa.Column:
    return sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)


def upgrade() -> None:
    op.create_table(
        "projects",
        sa.Column("project_id", sa.String(200), primary_key=True),
        _timestamp("created_at"),
    )
    op.create_table(
        "ir_artifacts",
        sa.Column("ir_id", sa.Uuid(), primary_key=True),
        sa.Column("revision", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column(
            "project_id", sa.String(200), sa.ForeignKey("projects.project_id"), nullable=False
        ),
        sa.Column("schema_version", sa.String(20), nullable=False),
        sa.Column("artifact_sha256", sa.String(64), nullable=False),
        _timestamp("stored_at"),
    )
    op.create_index("ix_ir_artifacts_project_id", "ir_artifacts", ["project_id"])


def downgrade() -> None:
    op.drop_table("ir_artifacts")
    op.drop_table("projects")
