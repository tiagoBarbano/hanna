"""Digest diário do mural (REQ-049..053)."""

from pathlib import Path

from alembic import op

from hanna.migrations.sqlsplit import split_sql_statements

revision = "v013"
down_revision = "v012"
branch_labels = None
depends_on = None

_SQL = Path(__file__).parent / "sql" / "V013__daily_digests.sql"


def upgrade() -> None:
    sql = _SQL.read_text(encoding="utf-8")
    for statement in split_sql_statements(sql):
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("Migrations do MVP são somente forward.")
