from alembic import context
from app.config import database

with database().begin() as connection:
    connection.exec_driver_sql("SELECT pg_advisory_xact_lock(92000)")
    context.configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()
