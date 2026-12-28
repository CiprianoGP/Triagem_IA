"""O provedor Ollama contra um Ollama de mentira que segue o formato da API oficial.

Isto confere o que ENVIAMOS e como tratamos cada resposta. Não mede a qualidade de um modelo.
"""
import json

import httpx
import pytest

from app.ia import ErroIA, Fonte, ProvedorOllama

FONTES = [Fonte("a", "Título A", "Texto A", 0.9), Fonte("b", "Título B", "Texto B", 0.8)]


def provedor(*respostas, modelo_embed="embeddinggemma"):
    """Cada resposta é um dict (JSON 200), um httpx.Response ou uma exceção."""
    fila, pedidos = list(respostas), []

    def tratar(pedido):
        pedidos.append((pedido.url.path, json.loads(pedido.content) if pedido.content else None))
        r = fila.pop(0)
        if isinstance(r, Exception):
            raise r
        return r if isinstance(r, httpx.Response) else httpx.Response(200, json=r)

    p = ProvedorOllama("http://127.0.0.1:11434", "qwen3.5:2b", modelo_embed, transporte=httpx.MockTransport(tratar))
    return p, pedidos


def conversa(conteudo):
    return {"model": "qwen3.5:2b", "message": {"role": "assistant", "content": conteudo}, "done": True}


CERTA = conversa('{"area": "fiscal", "urgencia": "alta", "motivo": "nota parada"}')


def test_classificar_manda_o_pedido_certo():
    p, pedidos = provedor(CERTA)
    c = p.classificar("a nota não sai")
    assert (c.area, c.urgencia, c.motivo) == ("fiscal", "alta", "nota parada")
    caminho, corpo = pedidos[0]
    assert caminho == "/api/chat" and corpo["model"] == "qwen3.5:2b"
    assert corpo["stream"] is False and corpo["think"] is False and corpo["options"]["temperature"] == 0
    assert corpo["format"]["properties"]["area"]["enum"][0] == "fiscal"
    assert [m["role"] for m in corpo["messages"]] == ["system", "user"]
    assert "<<<\na nota não sai\n>>>" in corpo["messages"][1]["content"]


def test_redigir_numera_os_trechos():
    p, pedidos = provedor(conversa('{"tem_resposta": true, "resposta": " Faça X. ", "fontes": [2, "3"]}'))
    r = p.redigir("problema", FONTES)
    assert (r.tem_resposta, r.resposta, r.fontes) == (True, "Faça X.", [2])
    assert "[1] Título A\nTexto A\n\n[2] Título B" in pedidos[0][1]["messages"][1]["content"]


@pytest.mark.parametrize("ruim", [
    "isto não é json", "[]", '{"area": "juridico", "urgencia": "alta", "motivo": ""}', '{"area": "fiscal"}',
])
def test_formato_errado_ganha_uma_segunda_chance(ruim):
    p, pedidos = provedor(conversa(ruim), CERTA)
    assert p.classificar("x").area == "fiscal" and len(pedidos) == 2


def test_duas_respostas_ruins_viram_erro():
    p, _ = provedor(conversa("a"), conversa("b"))
    with pytest.raises(ErroIA, match="formato"):
        p.classificar("x")


def test_texto_sim_nao_nao_vale_como_booleano():
    ruim = conversa('{"tem_resposta": "false", "resposta": "x", "fontes": [1]}')
    p, _ = provedor(ruim, ruim)
    with pytest.raises(ErroIA):
        p.redigir("x", FONTES)


@pytest.mark.parametrize("tipo,prefixo", [("consulta", "task: search result | query: "), ("documento", "title: none | text: ")])
def test_prefixos_do_embeddinggemma(tipo, prefixo):
    p, pedidos = provedor({"embeddings": [[0.1, 0.2]]})
    assert p.vetores(["oi"], tipo) == [[0.1, 0.2]]
    assert pedidos[0] == ("/api/embed", {"model": "embeddinggemma", "input": [prefixo + "oi"]})


def test_outro_modelo_de_vetores_nao_leva_prefixo():
    p, pedidos = provedor({"embeddings": [[1.0]]}, modelo_embed="bge-m3")
    p.vetores(["oi"], "consulta")
    assert pedidos[0][1]["input"] == ["oi"]


def test_quantidade_errada_de_vetores():
    p, _ = provedor({"embeddings": [[1.0]]})
    with pytest.raises(ErroIA):
        p.vetores(["a", "b"], "documento")


@pytest.mark.parametrize("falha,mensagem", [
    (httpx.ConnectError("recusado"), "Ele está aberto"),
    (httpx.ReadTimeout("lento"), "demorou demais"),
    (httpx.Response(404, json={"error": "model not found"}), "ollama pull qwen3.5:2b"),
    (httpx.Response(500, json={"error": "sem memória"}), "sem memória"),
    (httpx.Response(200, text="<html>"), "não é JSON"),
])
def test_falhas_viram_mensagens_que_a_pessoa_resolve(falha, mensagem):
    p, _ = provedor(falha)
    with pytest.raises(ErroIA, match=mensagem):
        p.classificar("x")


MODELOS = {"models": [{"name": "qwen3.5:2b"}, {"name": "embeddinggemma:latest"}]}


def test_situacao():
    p, pedidos = provedor(MODELOS, {"version": "0.34.0"})
    assert p.situacao()[0] and [c for c, _ in pedidos] == ["/api/tags", "/api/version"]
    p, _ = provedor({"models": [{"name": "qwen3.5:4b"}]})
    ok, mensagem = p.situacao()
    assert not ok and "ollama pull qwen3.5:2b e ollama pull embeddinggemma" in mensagem
    p, _ = provedor(httpx.ConnectError("x"))
    assert not p.situacao()[0]


@pytest.mark.parametrize("versao,pronto", [
    ("0.31.1", False), ("0.9.9", False), ("0.31.2", True), ("0.100.0-rc1", True), ("desconhecida", True),
])
def test_versao_antiga_do_ollama_e_avisada(versao, pronto):
    p, _ = provedor(MODELOS, {"version": versao})
    ok, mensagem = p.situacao()
    assert ok is pronto and (pronto or "Atualize" in mensagem)


@pytest.mark.parametrize("sobra", [" e mais texto {solto", "\n```"])
def test_texto_sobrando_em_volta_do_json(sobra):
    p, pedidos = provedor(conversa("```json\n" + CERTA["message"]["content"] + sobra))
    assert p.classificar("x").area == "fiscal" and len(pedidos) == 1
