"""Integrações MCP (REQ-061..070, RNF-015/016, RN-027..029)."""

from pathlib import Path

from alembic import op

from hanna.migrations.sqlsplit import split_sql_statements

revision = "v014"
down_revision = "v013"
branch_labels = None
depends_on = None

_SQL = Path(__file__).parent / "sql" / "V014__mcp.sql"


def upgrade() -> None:
    sql = _SQL.read_text(encoding="utf-8")
    for statement in split_sql_statements(sql):
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("Migrations do MVP são somente forward.")
