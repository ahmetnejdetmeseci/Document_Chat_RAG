from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from ..models import Base


def open_database(path):
    engine = create_engine(f"sqlite:///{path}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def configure(connection, _):
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA busy_timeout=5000")

    Base.metadata.create_all(engine)
    return sessionmaker(engine, expire_on_commit=False)
