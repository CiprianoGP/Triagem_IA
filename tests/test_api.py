import pytest

from app import avaliacao, config
from app.ia import ErroIA
from app.models import Chamado, Documento

from .conftest import LOGIN

NOTA = "Não consigo emitir a nota, aparece uma rejeição."


@pytest.mark.parametrize("metodo,caminho", [
    ("get", "/api/chamados"), ("post", "/api/chamados"), ("get", "/api/chamados/1"),
    ("post", "/api/chamados/1/aprovar"), ("post", "/api/chamados/1/descartar"),
    ("post", "/api/chamados/1/reanalisar"), ("get", "/api/base"), ("get", "/api/indicadores"), ("get", "/api/ia"),
])
def test_tudo_exige_login(ambiente, metodo, caminho):
    assert getattr(ambiente.http, metodo)(caminho).status_code == 401


def test_token_adulterado_e_recusado(ambiente):
    r = ambiente.http.get("/api/chamados", headers={"Authorization": ambiente.auth["Authorization"][:-3] + "abc"})
    assert r.status_code == 401


def test_login_errado_e_bloqueio(ambiente):
    for _ in range(5):
        r = ambiente.http.post("/api/login", json={**LOGIN, "senha": "errada"})
        assert r.status_code == 401 and r.json()["detail"] == "E-mail ou senha incorretos."
    assert ambiente.http.post("/api/login", json=LOGIN).status_code == 429


def test_senha_nao_e_aparada_mas_email_sim(ambiente):
    assert ambiente.http.post("/api/login", json={**LOGIN, "senha": LOGIN["senha"] + " "}).status_code == 401
    assert ambiente.http.post("/api/login", json={**LOGIN, "email": " TESTE@exemplo.com "}).status_code == 200


def test_chamado_entra_na_fila_e_e_analisado(ambiente):
    antes = ambiente.novo(NOTA, processar=False)
    assert antes["situacao"] == "na_fila" and antes["area"] is None
    assert ambiente.app.state.fila.processar_pendentes() == 1
    c = ambiente.get(f"/api/chamados/{antes['id']}").json()
    assert (c["situacao"], c["area"], c["area_ia"]) == ("aguardando_revisao", "fiscal", "fiscal")
    assert c["resposta_ia"] and c["fontes"][0]["codigo"] == "nota-fiscal" and c["fontes"][0]["citada"]


@pytest.mark.parametrize("corpo", [
    {"solicitante": "A", "empresa": "Loja", "texto": "texto suficiente"},
    {"solicitante": "Ana", "empresa": "Loja", "texto": "   curto   "},
    {"solicitante": "Ana", "empresa": "Loja", "texto": "x" * 2001},
    {"solicitante": "Ana", "empresa": "Loja", "texto": "texto suficiente", "situacao": "respondido"},
])
def test_entrada_invalida(ambiente, corpo):
    assert ambiente.post("/api/chamados", corpo).status_code == 422


def test_caractere_nulo_e_removido(ambiente):
    assert ambiente.novo("texto com\u0000 caractere nulo", processar=False)["texto"] == "texto com caractere nulo"


def aprovar(ambiente, c, resposta=None, **extra):
    return ambiente.post(f"/api/chamados/{c['id']}/aprovar", {
        "area": "fiscal", "urgencia": c["urgencia"] or "media", "resposta": resposta or c["resposta_ia"], **extra})


def test_aprovar_sem_editar_e_editando(ambiente):
    igual = ambiente.novo(NOTA)
    r = aprovar(ambiente, igual, igual["resposta_ia"].replace("\n", "\r\n"))
    assert r.json()["situacao"] == "respondido" and r.json()["editada"] is False
    editado = ambiente.novo(NOTA)
    assert aprovar(ambiente, editado, "Outra resposta.").json()["editada"] is True


def test_nao_aprova_duas_vezes_nem_antes_da_analise(ambiente):
    pendente = ambiente.novo(NOTA, processar=False)
    assert aprovar(ambiente, pendente, "Resposta.").status_code == 409
    ambiente.app.state.fila.processar_pendentes()
    c = ambiente.get(f"/api/chamados/{pendente['id']}").json()
    assert aprovar(ambiente, c).status_code == 200
    assert aprovar(ambiente, c).status_code == 409
    for acao in ("descartar", "reanalisar"):
        assert ambiente.post(f"/api/chamados/{c['id']}/{acao}").status_code == 409


def test_guardar_na_base_so_quando_pedido(ambiente):
    def documentos():
        with ambiente.sessoes() as db:
            return db.query(Documento).count()
    inicio = documentos()
    aprovar(ambiente, ambiente.novo(NOTA))
    assert documentos() == inicio
    c = ambiente.novo("Minha máquina de café quebrou.")
    aprovar(ambiente, c, "Ligue para a assistência da cafeteira.", guardar_na_base=True)
    assert documentos() == inicio + 1
    novo = ambiente.novo("A máquina de café quebrou de novo.")
    assert novo["fontes"][0]["codigo"] == f"chamado-{c['id']}"


def test_avaliacao_ignora_o_que_foi_guardado_no_dia_a_dia(ambiente):
    c = ambiente.novo("Vocês fazem registro de marca?")
    aprovar(ambiente, c, "Não fazemos registro de marca.", guardar_na_base=True)
    with ambiente.sessoes() as db:
        r = avaliacao.rodar(db, ambiente.provedor, config.PASTA_BASE / "avaliacao.json")
        assert not any(f.startswith("chamado-") for d in r.detalhes for f in d["fontes"])


def test_resumo_da_avaliacao():
    base = {"area": "fiscal", "area_esperada": "fiscal", "urgencia": "alta", "urgencia_esperada": "baixa",
            "erro": None, "segundos": 2}
    r = avaliacao.resumir([
        {**base, "fonte_esperada": "a", "fontes": ["b", "a"], "citadas": ["b"], "respondeu": True},
        {**base, "fonte_esperada": None, "fontes": [], "citadas": [], "respondeu": True},
        {**base, "fonte_esperada": None, "fontes": [], "citadas": [], "respondeu": False, "erro": "x"},
    ])
    assert r["area"]["percentual"] == 100.0 and r["urgencia"]["acertos"] == 0
    assert (r["busca"]["acertos"], r["citacao"]["acertos"]) == (1, 0)
    assert r["recusa"] == {"acertos": 0, "total": 2, "percentual": 0.0}   # erro não conta como recusa certa
    assert r["erros"] == 1 and r["segundos_por_chamado"] == 2.0


def test_conjunto_de_prova_aponta_para_documentos_que_existem(ambiente):
    import json
    casos = json.loads((config.PASTA_BASE / "avaliacao.json").read_text(encoding="utf-8"))
    with ambiente.sessoes() as db:
        codigos = {d.codigo for d in db.query(Documento)}
    assert len(casos) == 28 and {c["fonte"] for c in casos if c["fonte"]} <= codigos


def test_reanalise_que_falha_nao_deixa_o_rascunho_antigo(ambiente):
    c = ambiente.novo(NOTA)
    assert ambiente.post(f"/api/chamados/{c['id']}/reanalisar").json()["situacao"] == "na_fila"

    def falhar(texto):
        raise ErroIA("Ollama fechado.")
    ambiente.app.state.fila.provedor = type(ambiente.provedor)()
    ambiente.app.state.fila.provedor.classificar = falhar
    ambiente.app.state.fila.processar_pendentes()
    d = ambiente.get(f"/api/chamados/{c['id']}").json()
    assert (d["situacao"], d["aviso"], d["resposta_ia"], d["fontes"]) == ("falhou", "Ollama fechado.", None, [])
    r = aprovar(ambiente, d, "Respondi à mão.")          # mesmo sem IA a pessoa responde
    assert r.status_code == 200
    assert ambiente.get("/api/indicadores").json()["uso"]["revisados"] == 0


def test_erro_inesperado_nao_trava_a_fila(ambiente):
    primeiro = ambiente.novo("estoura aqui por favor", processar=False)
    segundo = ambiente.novo(NOTA, processar=False)
    original = ambiente.provedor.classificar

    def classificar(texto):
        if "estoura" in texto:
            raise KeyError("x")
        return original(texto)
    ambiente.app.state.fila.provedor = type(ambiente.provedor)()
    ambiente.app.state.fila.provedor.classificar = classificar
    assert ambiente.app.state.fila.processar_pendentes() == 2
    assert ambiente.get(f"/api/chamados/{primeiro['id']}").json()["situacao"] == "falhou"
    assert ambiente.get(f"/api/chamados/{segundo['id']}").json()["situacao"] == "aguardando_revisao"


def test_analise_interrompida_volta_para_a_fila(ambiente):
    c = ambiente.novo(NOTA, processar=False)
    with ambiente.sessoes() as db:
        db.get(Chamado, c["id"]).situacao = "analisando"
        db.commit()
    ambiente.app.state.fila.recuperar_interrompidos()
    assert ambiente.get(f"/api/chamados/{c['id']}").json()["situacao"] == "na_fila"


def test_indicadores_contam_o_que_a_pessoa_manteve(ambiente):
    aprovar(ambiente, ambiente.novo(NOTA))
    c = ambiente.novo(NOTA)
    ambiente.post(f"/api/chamados/{c['id']}/aprovar", {"area": "suporte", "urgencia": c["urgencia"], "resposta": "Outra."})
    assert ambiente.get("/api/indicadores").json()["uso"] == {
        "revisados": 2, "area_mantida": 1, "urgencia_mantida": 2, "com_sugestao": 2, "enviada_sem_editar": 1}


def test_cabecalhos_de_seguranca(ambiente):
    r = ambiente.http.get("/")
    assert r.status_code == 200 and "default-src 'self'" in r.headers["content-security-policy"]
    assert ambiente.get("/api/chamados").headers["cache-control"] == "no-store"


def test_a_fila_em_segundo_plano_funciona(tmp_path):
    """A thread de verdade, com banco em arquivo (como no uso normal)."""
    import time

    from app.db import criar_engine
    from .conftest import montar

    engine = criar_engine(f"sqlite:///{tmp_path / 't.db'}")
    _, sessoes, provedor = montar(engine)
    from app.fila import Fila
    fila = Fila(sessoes, provedor, intervalo=0.05)
    with sessoes() as db:
        # ficou "analisando" porque o programa fechou no meio: iniciar() precisa resgatar
        db.add(Chamado(solicitante="Ana", empresa="Loja", texto=NOTA, situacao="analisando"))
        db.commit()
    fila.iniciar()
    try:
        for _ in range(100):
            with sessoes() as db:
                situacao = db.get(Chamado, 1).situacao
            if situacao == "aguardando_revisao":
                break
            time.sleep(0.05)
        assert situacao == "aguardando_revisao"
    finally:
        fila.parar()
        engine.dispose()
