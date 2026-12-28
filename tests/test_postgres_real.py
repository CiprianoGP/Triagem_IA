"""Fluxo completo em um PostgreSQL de verdade. Só roda com TRIAGEM_TEST_PG=host:porta:usuario:senha."""
import os
import secrets

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL
from sqlalchemy.exc import IntegrityError

from app.models import Chamado

from .conftest import Ambiente

ALVO = os.environ.get("TRIAGEM_TEST_PG")
pytestmark = pytest.mark.skipif(not ALVO, reason="defina TRIAGEM_TEST_PG para rodar")


@pytest.fixture
def pg():
    host, porta, usuario, senha = ALVO.split(":", 3)
    nome = f"triagem_teste_{secrets.token_hex(4)}"
    url = lambda banco: URL.create("postgresql+psycopg", usuario, senha, host, int(porta), banco)  # noqa: E731
    admin = create_engine(url("postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(text(f"CREATE DATABASE {nome} ENCODING 'UTF8' TEMPLATE template0"))
    engine = create_engine(url(nome))
    try:
        yield Ambiente(engine)
    finally:
        engine.dispose()
        with admin.connect() as c:
            c.execute(text(f"DROP DATABASE {nome} WITH (FORCE)"))
        admin.dispose()


def test_fluxo_completo(pg):
    c = pg.novo("Não consigo emitir a nota, aparece uma rejeição. Ação: ç ã é 🚚")
    assert c["situacao"] == "aguardando_revisao" and c["texto"].endswith("🚚")
    r = pg.post(f"/api/chamados/{c['id']}/aprovar",
                {"area": "fiscal", "urgencia": "alta", "resposta": "Corrigido à mão.", "guardar_na_base": True})
    assert r.status_code == 200 and r.json()["editada"]
    assert pg.post(f"/api/chamados/{c['id']}/descartar").status_code == 409
    assert pg.get("/api/indicadores").json()["uso"]["revisados"] == 1
    outro = pg.novo("Outra nota rejeitada")
    assert pg.post(f"/api/chamados/{outro['id']}/reanalisar").json()["fontes"] == []


def test_o_banco_recusa_valores_fora_da_lista(pg):
    with pg.sessoes() as db:
        db.add(Chamado(solicitante="a", empresa="b", texto="c", area="juridico"))
        with pytest.raises(IntegrityError):
            db.commit()
