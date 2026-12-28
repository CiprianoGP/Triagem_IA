"""O fluxo de um chamado: classificar, buscar, redigir e conferir. Nada é enviado sozinho."""
import time
from dataclasses import dataclass

from sqlalchemy import update
from sqlalchemy.orm import Session

from . import busca, config
from .ia.base import Classificacao, ErroIA, Fonte, Provedor
from .models import Chamado, ChamadoFonte

SEM_FONTE = "Não encontrei na base nada sobre este assunto. Responda à mão."
MODELO_DESISTIU = "Os trechos encontrados não resolvem o problema. Responda à mão."


@dataclass
class Analise:
    classificacao: Classificacao
    fontes: list[Fonte]
    citadas: set[int]        # posições (1, 2, 3...) em `fontes`
    resposta: str | None
    aviso: str | None


def analisar(db: Session, provedor: Provedor, texto: str, so_original: bool = False) -> Analise:
    classificacao = provedor.classificar(texto)
    fontes = busca.buscar(db, provedor, texto, config.TRECHOS_POR_CHAMADO, config.LIMIAR,
                          so_original)
    if not fontes:
        return Analise(classificacao, [], set(), None, SEM_FONTE)
    rascunho = provedor.redigir(texto, fontes)
    # só vale citação de um trecho que foi mesmo entregue ao modelo
    citadas = {n for n in rascunho.fontes if 1 <= n <= len(fontes)}
    if not rascunho.tem_resposta or not rascunho.resposta:
        return Analise(classificacao, fontes, set(), None, MODELO_DESISTIU)
    if not citadas:
        # resposta sem fonte pode ser invenção: não mostramos como sugestão
        return Analise(classificacao, fontes, set(), None,
                       "O modelo respondeu sem citar nenhuma fonte, então a resposta foi descartada.")
    return Analise(classificacao, fontes, citadas, rascunho.resposta, None)


def mudar_situacao(db: Session, chamado: Chamado, de: tuple[str, ...], **valores) -> bool:
    """Só muda se o chamado AINDA estiver em uma das situações `de` (um UPDATE com condição).

    Sem isso, duas ações ao mesmo tempo (a fila começando a análise e a pessoa descartando,
    por exemplo) poderiam uma desfazer a outra.
    """
    mudou = db.execute(update(Chamado).where(Chamado.id == chamado.id, Chamado.situacao.in_(de))
                       .values(**valores).execution_options(synchronize_session=False)).rowcount == 1
    db.commit()
    db.refresh(chamado)
    return mudou


def processar(db: Session, provedor: Provedor, chamado: Chamado) -> None:
    """Analisa um chamado e grava o resultado para revisão humana."""
    inicio = time.monotonic()
    if not mudar_situacao(db, chamado, ("na_fila",), situacao="analisando"):
        return                        # alguém descartou antes de a análise começar
    try:
        analise = analisar(db, provedor, chamado.texto)
    except ErroIA as erro:
        chamado.situacao, chamado.aviso = "falhou", str(erro)
        db.commit()
        return
    c = analise.classificacao
    chamado.area_ia = chamado.area = c.area
    chamado.urgencia_ia = chamado.urgencia = c.urgencia
    chamado.motivo_ia = c.motivo
    chamado.resposta_ia = analise.resposta
    chamado.aviso = analise.aviso
    chamado.modelo_usado = provedor.modelo_chat
    chamado.duracao_ms = int((time.monotonic() - inicio) * 1000)
    chamado.fontes = [
        ChamadoFonte(posicao=i, codigo=f.codigo, titulo=f.titulo, texto=f.texto,
                     semelhanca=f.semelhanca, citada=i in analise.citadas)
        for i, f in enumerate(analise.fontes, 1)
    ]
    chamado.situacao = "aguardando_revisao"
    db.commit()
