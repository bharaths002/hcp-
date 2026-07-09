"""initial schema - reps, hcps, interactions

Revision ID: 0001_initial
Revises:
Create Date: 2026-07-09

"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None

interaction_type_enum = postgresql.ENUM(
    "meeting", "call", "email", "virtual_meeting", "conference", "other",
    name="interaction_type_enum",
)
sentiment_enum = postgresql.ENUM(
    "positive", "neutral", "negative",
    name="sentiment_enum",
)
log_source_enum = postgresql.ENUM(
    "form", "chat",
    name="log_source_enum",
)

# Separate references with create_type=False for use inside create_table —
# we create/drop the types explicitly ourselves below, so these must NOT
# try to auto-create again when the table is built (that caused
# psycopg2.errors.DuplicateObject on a second run).
interaction_type_enum_col = interaction_type_enum.copy()
interaction_type_enum_col.create_type = False
sentiment_enum_col = sentiment_enum.copy()
sentiment_enum_col.create_type = False
log_source_enum_col = log_source_enum.copy()
log_source_enum_col.create_type = False


def upgrade() -> None:
    bind = op.get_bind()
    interaction_type_enum.create(bind, checkfirst=True)
    sentiment_enum.create(bind, checkfirst=True)
    log_source_enum.create(bind, checkfirst=True)

    op.create_table(
        "reps",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("region", sa.String(120), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    op.create_table(
        "hcps",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("specialty", sa.String(150), nullable=True),
        sa.Column("hospital_affiliation", sa.String(200), nullable=True),
        sa.Column("city", sa.String(120), nullable=True),
        sa.Column("phone", sa.String(30), nullable=True),
        sa.Column("email", sa.String(255), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_hcps_name", "hcps", ["name"])

    op.create_table(
        "interactions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("hcp_id", sa.Integer(), sa.ForeignKey("hcps.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("rep_id", sa.Integer(), sa.ForeignKey("reps.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("interaction_type", interaction_type_enum_col, nullable=False),
        sa.Column("interaction_datetime", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attendees", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("topics_discussed", sa.Text(), nullable=True),
        sa.Column("materials_shared", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("samples_distributed", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("sentiment", sentiment_enum_col, nullable=True),
        sa.Column("outcomes", sa.Text(), nullable=True),
        sa.Column("follow_up_actions", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("ai_suggested_follow_ups", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("source", log_source_enum_col, nullable=False, server_default="form"),
        sa.Column("raw_chat_transcript", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_interactions_hcp_id", "interactions", ["hcp_id"])
    op.create_index("ix_interactions_rep_id", "interactions", ["rep_id"])


def downgrade() -> None:
    op.drop_index("ix_interactions_rep_id", table_name="interactions")
    op.drop_index("ix_interactions_hcp_id", table_name="interactions")
    op.drop_table("interactions")
    op.drop_index("ix_hcps_name", table_name="hcps")
    op.drop_table("hcps")
    op.drop_table("reps")

    bind = op.get_bind()
    log_source_enum.drop(bind, checkfirst=True)
    sentiment_enum.drop(bind, checkfirst=True)
    interaction_type_enum.drop(bind, checkfirst=True)