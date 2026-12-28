"""Os testes rodam sempre no modo simulado e com SQLite, mesmo que o seu .env diga outra coisa."""
import os

os.environ.update(
    TRIAGEM_BANCO="sqlite", TRIAGEM_PROVEDOR="simulado", TRIAGEM_LIMIAR="0.20", TRIAGEM_TRECHOS="3",
    TRIAGEM_PBKDF2_ITERACOES="1000", TRIAGEM_SEGREDO="segredo-apenas-para-os-testes-000000000000",
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app import admin, busca, config, conhecimento, security  # noqa: E402
from app.db import Base, criar_engine, get_db  # noqa: E402
from app.ia import ProvedorSimulado  # noqa: E402
from app.main import criar_app  # noqa: E402

LOGIN = {"email": "teste@exemplo.com", "senha": "senha-de-teste-123"}


def montar(engine):
    """Banco com a base carregada, um usuário e um cliente HTTP (a fila é acionada à mão)."""
    Base.metadata.create_all(engine)
    sessoes = sessionmaker(bind=engine, expire_on_commit=False)
    provedor = ProvedorSimulado()
    with sessoes() as db:
        conhecimento.carregar_pasta(db, config.PASTA_BASE)
        admin.criar_usuario(db, "Teste", LOGIN["email"], LOGIN["senha"])
        busca.indexar(db, provedor)

    def sessao_de_teste():
        with sessoes() as db:
            yield db

    aplicacao = criar_app(sessoes=sessoes, iniciar_fila=False)
    aplicacao.dependency_overrides[get_db] = sessao_de_teste
    return aplicacao, sessoes, provedor


class Ambiente:
    def __init__(self, engine):
        self.app, self.sessoes, self.provedor = montar(engine)
        self.http = TestClient(self.app)
        token = self.http.post("/api/login", json=LOGIN).json()["token"]
        self.auth = {"Authorization": f"Bearer {token}"}

    def get(self, caminho):
        return self.http.get(caminho, headers=self.auth)

    def post(self, caminho, corpo=None):
        return self.http.post(caminho, headers=self.auth, json=corpo)

    def novo(self, texto, processar=True):
        r = self.post("/api/chamados", {"solicitante": "Ana", "empresa": "Loja Fictícia", "texto": texto})
        assert r.status_code == 201, r.text
        if processar:
            self.app.state.fila.processar_pendentes()
        return self.get(f"/api/chamados/{r.json()['id']}").json()


@pytest.fixture(autouse=True)
def limpar_limitador():
    security.limitador._falhas.clear()


@pytest.fixture
def ambiente():
    engine = criar_engine("sqlite://")
    yield Ambiente(engine)
    engine.dispose()
