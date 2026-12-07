"""aprovações, ferramentas e permissões."""

from pathlib import Path

from alembic import op

from hanna.migrations.sqlsplit import split_sql_statements

revision = "v007"
down_revision = "v006"
branch_labels = None
depends_on = None

_SQL = Path(__file__).parent / "sql" / "V007__approvals_tools.sql"


def upgrade() -> None:
    sql = _SQL.read_text(encoding="utf-8")
    for statement in split_sql_statements(sql):
        op.execute(statement)


def downgrade() -> None:
    raise NotImplementedError("Migrations do MVP são somente forward.")
