from sqlalchemy import create_engine, event

from config import DATABASE_URL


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


@event.listens_for(engine, "connect")
def tune(connection, _):
    """Compiling queries (JIT) costs more time than it saves at this size."""
    with connection.cursor() as cursor:
        cursor.execute("SET jit = off")
        cursor.execute("SET work_mem = '16MB'")
    connection.commit()
