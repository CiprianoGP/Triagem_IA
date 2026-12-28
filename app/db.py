"""Conexão com o banco. PostgreSQL no uso normal; SQLite para testar sem instalar nada."""
from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import URL
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool

from . import config


class Base(DeclarativeBase):
    pass


def url_postgres(banco: str) -> URL:
    # URL.create cuida de senhas com @, # e outros caracteres que quebrariam uma URL montada à mão
    return URL.create("postgresql+psycopg", username=config.PG_USUARIO, password=config.PG_SENHA or None,
                      host=config.PG_HOST, port=config.PG_PORTA, database=banco)


def criar_engine(url=None):
    if url is None:
        if config.BANCO == "postgres":
            url = url_postgres(config.PG_BANCO)
        else:
            config.PASTA_DADOS.mkdir(parents=True, exist_ok=True)
            url = f"sqlite:///{config.PASTA_DADOS / 'triagem.db'}"
    if str(url).startswith("sqlite"):
        opcoes = {"connect_args": {"check_same_thread": False}}
        if str(url) == "sqlite://":
            opcoes["poolclass"] = StaticPool
        engine = create_engine(url, **opcoes)
        event.listen(engine, "connect", lambda con, _: con.execute("PRAGMA foreign_keys=ON"))
        return engine
    return create_engine(url, pool_pre_ping=True)


def criar_banco_se_faltar() -> bool:
    """No PostgreSQL, cria o banco da aplicação na primeira execução."""
    if config.BANCO != "postgres":
        return False
    admin = create_engine(url_postgres("postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as conexao:
            existe = conexao.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": config.PG_BANCO})
            if existe:
                return False
            nome = admin.dialect.identifier_preparer.quote_identifier(config.PG_BANCO)
            conexao.execute(text(f"CREATE DATABASE {nome} ENCODING 'UTF8' TEMPLATE template0"))
            return True
    finally:
        admin.dispose()


engine = criar_engine()
Sessao = sessionmaker(bind=engine, expire_on_commit=False)


def get_db():
    with Sessao() as sessao:
        yield sessao
