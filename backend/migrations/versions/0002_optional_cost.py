"""Distinguish unknown provider cost from a measured zero."""
from alembic import op
import sqlalchemy as sa

revision = '0002_optional_cost'
down_revision = '0001_initial'
_TABLES = ('benchmark_runs', 'agent_executions')


def upgrade():
    for table in _TABLES:
        # 0001 creates fresh databases from current metadata.
        columns = sa.inspect(op.get_bind()).get_columns(table)
        if next(c['nullable'] for c in columns if c['name'] == 'estimated_cost_usd'):
            continue
        with op.batch_alter_table(table) as batch:
            batch.alter_column('estimated_cost_usd', existing_type=sa.Float(), nullable=True)
        op.execute(sa.text(f"UPDATE {table} SET estimated_cost_usd = NULL "
                           "WHERE lower(provider) != 'mock' AND estimated_cost_usd = 0"))
    # Legacy, precomputed report JSON is a historical snapshot; do not rewrite it.
    op.execute(sa.text("DELETE FROM evaluation_metrics WHERE name = 'estimated_cost_usd' "
                       "AND run_id IN (SELECT id FROM benchmark_runs WHERE estimated_cost_usd IS NULL)"))


def downgrade():
    for table in _TABLES:
        op.execute(sa.text(f"UPDATE {table} SET estimated_cost_usd = 0 WHERE estimated_cost_usd IS NULL"))
        with op.batch_alter_table(table) as batch:
            batch.alter_column('estimated_cost_usd', existing_type=sa.Float(), nullable=False)
