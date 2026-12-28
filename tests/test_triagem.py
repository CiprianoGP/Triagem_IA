"""As regras que protegem a pessoa de uma resposta inventada."""
import pytest

from app import busca, conhecimento, triagem
from app.ia import Classificacao, ProvedorSimulado, Rascunho
from app.models import Chamado, Documento, Trecho

TEXTO = "A nota foi rejeitada e não consigo emitir."


class Modelo(ProvedorSimulado):
    """Devolve o rascunho que o teste mandar, no lugar de um modelo de verdade."""

    def __init__(self, rascunho):
        self.rascunho, self.recebidas = rascunho, None

    def classificar(self, texto):
        return Classificacao("fiscal", "alta", "teste")

    def redigir(self, texto, fontes):
        self.recebidas = fontes
        return self.rascunho


def analisar(ambiente, rascunho, texto=TEXTO):
    with ambiente.sessoes() as db:
        return triagem.analisar(db, Modelo(rascunho), texto)


def test_resposta_com_citacao_valida_vira_rascunho(ambiente):
    a = analisar(ambiente, Rascunho(True, "Abra Fiscal > Notas.", [1]))
    assert a.resposta == "Abra Fiscal > Notas." and a.citadas == {1} and a.aviso is None


def test_resposta_sem_citacao_e_descartada(ambiente):
    a = analisar(ambiente, Rascunho(True, "Pode pagar em qualquer dia.", []))
    assert a.resposta is None and "sem citar" in a.aviso


@pytest.mark.parametrize("numeros", [[9], [0], [-1]])
def test_citacao_de_trecho_que_nao_foi_entregue_nao_conta(ambiente, numeros):
    assert analisar(ambiente, Rascunho(True, "Inventei.", numeros)).resposta is None


def test_citacoes_invalidas_sao_removidas(ambiente):
    assert analisar(ambiente, Rascunho(True, "Ok.", [1, 7])).citadas == {1}


@pytest.mark.parametrize("rascunho", [Rascunho(False, "texto", [1]), Rascunho(True, "", [1])])
def test_modelo_pode_desistir(ambiente, rascunho):
    a = analisar(ambiente, rascunho)
    assert a.resposta is None and a.citadas == set() and a.aviso == triagem.MODELO_DESISTIU


def test_sem_trecho_parecido_o_modelo_nem_e_chamado(ambiente):
    with ambiente.sessoes() as db:
        modelo = Modelo(Rascunho(True, "x", [1]))
        a = triagem.analisar(db, modelo, "zzz qqq www")
    assert modelo.recebidas is None and a.aviso == triagem.SEM_FONTE and a.classificacao.area == "fiscal"


def test_busca_ordena_respeita_limite_e_nao_repete_documento(ambiente):
    with ambiente.sessoes() as db:
        fontes = busca.buscar(db, ambiente.provedor, "nota rejeitada certificado XML cancelar", 3, 0.0)
    assert len(fontes) == 3 and len({f.codigo for f in fontes}) == 3
    assert [f.semelhanca for f in fontes] == sorted((f.semelhanca for f in fontes), reverse=True)


def test_indexar_so_refaz_quando_o_modelo_muda(ambiente):
    with ambiente.sessoes() as db:
        assert busca.indexar(db, ambiente.provedor) == 0
        outro = ProvedorSimulado()
        outro.modelo_embed = "outro"
        assert busca.indexar(db, outro) == db.query(Trecho).count() > 20
        assert busca.buscar(db, ambiente.provedor, TEXTO, 3, 0.0) == []   # vetores de outro modelo não se misturam


def test_recarregar_a_base_nao_duplica_nem_perde_vetores(ambiente):
    from app import config
    with ambiente.sessoes() as db:
        antes = db.query(Documento).count()
        conhecimento.carregar_pasta(db, config.PASTA_BASE)
        assert db.query(Documento).count() == antes == 14
        assert db.query(Trecho).filter(Trecho.vetor.is_(None)).count() == 0


def test_manual_sem_area_valida_e_recusado(tmp_path):
    arquivo = tmp_path / "ruim.md"
    arquivo.write_text("# T\narea: juridico\n## S\ntexto\n", encoding="utf-8")
    with pytest.raises(ValueError):
        conhecimento.ler_manual(arquivo)


def test_chamado_descartado_antes_da_analise_continua_descartado(ambiente):
    c = ambiente.novo("Meu sistema travou.", processar=False)
    with ambiente.sessoes() as db:
        velho = db.get(Chamado, c["id"])                       # a fila já tinha lido o chamado
        assert ambiente.post(f"/api/chamados/{c['id']}/descartar").status_code == 200
        triagem.processar(db, ambiente.provedor, velho)
    depois = ambiente.get(f"/api/chamados/{c['id']}").json()
    assert depois["situacao"] == "descartado" and depois["area_ia"] is None
