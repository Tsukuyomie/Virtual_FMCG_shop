from sqlalchemy import create_engine, event

from config import DATABASE_URL, DB_SCHEMA


def normalise_url(url: str) -> str:
    """Name the driver explicitly: SQLAlchemy's default differs between versions."""
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg2://" + url[len(prefix):]
    return url


if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL is not set. Example: postgresql://user:password@localhost:5432/fmcg"
    )

# pool_pre_ping replaces connections the database dropped while the app was idle.
engine = create_engine(normalise_url(DATABASE_URL), pool_pre_ping=True, pool_recycle=300)


@event.listens_for(engine, "begin")
def prepare(connection) -> None:
    """Applies to one transaction only, so it is safe with connection poolers."""
    connection.exec_driver_sql(f'SET LOCAL search_path TO "{DB_SCHEMA}"')
    # Compiling queries (JIT) costs more time than it saves at this size.
    connection.exec_driver_sql("SET LOCAL jit = off")
    connection.exec_driver_sql("SET LOCAL work_mem = '16MB'")
