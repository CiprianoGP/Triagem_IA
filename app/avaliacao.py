"""Mede o acerto contra chamados de teste com resposta conhecida (base/avaliacao.json)."""
import json
import time
from pathlib import Path

from sqlalchemy.orm import Session

from . import busca, config, triagem
from .ia.base import ErroIA, Provedor
from .models import Avaliacao


def _taxa(acertos: int, total: int) -> dict:
    return {"acertos": acertos, "total": total, "percentual": round(100 * acertos / total, 1) if total else None}


def resumir(detalhes: list[dict]) -> dict:
    com_fonte = [d for d in detalhes if d["fonte_esperada"]]
    sem_fonte = [d for d in detalhes if not d["fonte_esperada"]]
    tempos = [d["segundos"] for d in detalhes if not d["erro"]]
    return {
        "area": _taxa(sum(d["area"] == d["area_esperada"] for d in detalhes), len(detalhes)),
        "urgencia": _taxa(sum(d["urgencia"] == d["urgencia_esperada"] for d in detalhes), len(detalhes)),
        # a busca trouxe o documento certo entre os primeiros?
        "busca": _taxa(sum(d["fonte_esperada"] in d["fontes"] for d in com_fonte), len(com_fonte)),
        # a resposta citou o documento certo?
        "citacao": _taxa(sum(d["fonte_esperada"] in d["citadas"] for d in com_fonte), len(com_fonte)),
        # quando a base não tem a resposta, o sistema se calou?
        "recusa": _taxa(sum(not d["respondeu"] and not d["erro"] for d in sem_fonte), len(sem_fonte)),
        "erros": sum(bool(d["erro"]) for d in detalhes),
        "segundos_por_chamado": round(sum(tempos) / len(tempos), 1) if tempos else None,
    }


def rodar(db: Session, provedor: Provedor, arquivo: Path, limite: int | None = None, avisar=None) -> Avaliacao:
    casos = json.loads(arquivo.read_text(encoding="utf-8"))[:limite]
    busca.indexar(db, provedor)
    detalhes = []
    for numero, caso in enumerate(casos, 1):
        inicio = time.monotonic()
        d = {"texto": caso["texto"], "area_esperada": caso["area"], "urgencia_esperada": caso["urgencia"],
             "fonte_esperada": caso["fonte"], "area": None, "urgencia": None, "fontes": [], "citadas": [],
             "respondeu": False, "maior_semelhanca": None, "erro": None}
        try:
            a = triagem.analisar(db, provedor, caso["texto"], so_original=True)
            d.update(area=a.classificacao.area, urgencia=a.classificacao.urgencia,
                     fontes=[f.codigo for f in a.fontes],
                     citadas=[a.fontes[i - 1].codigo for i in sorted(a.citadas)],
                     respondeu=a.resposta is not None,
                     maior_semelhanca=a.fontes[0].semelhanca if a.fontes else None)
        except ErroIA as erro:
            d["erro"] = str(erro)
        d["segundos"] = round(time.monotonic() - inicio, 2)
        detalhes.append(d)
        if avisar:
            avisar(numero, len(casos), d)

    registro = Avaliacao(provedor=provedor.nome, modelo_chat=provedor.modelo_chat,
                         modelo_embed=provedor.modelo_embed, total=len(detalhes),
                         resumo={**resumir(detalhes), "limiar": config.LIMIAR}, detalhes=detalhes)
    db.add(registro)
    db.commit()
    return registro
