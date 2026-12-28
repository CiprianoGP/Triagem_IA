"""Busca por semelhança feita em Python: compara o vetor do chamado com o de cada trecho.

Para algumas centenas de trechos isso leva milissegundos. Com dezenas de milhares,
o caminho seria a extensão pgvector do PostgreSQL.
"""
import math

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from .ia.base import Fonte, Provedor
from .models import Trecho


def cosseno(a: list[float], b: list[float]) -> float:
    if len(a) != len(b):
        return 0.0
    normas = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return sum(x * y for x, y in zip(a, b)) / normas if normas else 0.0


def indexar(db: Session, provedor: Provedor, lote: int = 16) -> int:
    """Calcula o vetor dos trechos novos ou feitos com outro modelo. Devolve quantos."""
    pendentes = db.scalars(
        select(Trecho).where(or_(Trecho.modelo_vetor.is_(None), Trecho.modelo_vetor != provedor.modelo_embed))
    ).all()
    for inicio in range(0, len(pendentes), lote):
        parte = pendentes[inicio:inicio + lote]
        vetores = provedor.vetores([f"{t.titulo}\n{t.texto}" for t in parte], "documento")
        for trecho, vetor in zip(parte, vetores):
            trecho.vetor, trecho.modelo_vetor = vetor, provedor.modelo_embed
        db.commit()
    return len(pendentes)


def buscar(db: Session, provedor: Provedor, texto: str, quantos: int, limiar: float,
           so_original: bool = False) -> list[Fonte]:
    """Os trechos mais parecidos, no máximo um por documento, do mais para o menos parecido."""
    consulta = provedor.vetores([texto], "consulta")[0]
    trechos = db.scalars(
        select(Trecho).options(joinedload(Trecho.documento))
        .where(Trecho.modelo_vetor == provedor.modelo_embed)
    ).all()
    notas = sorted(((cosseno(consulta, t.vetor), t) for t in trechos), key=lambda par: (-par[0], par[1].id))
    escolhidos, vistos = [], set()
    for nota, trecho in notas:
        if nota < limiar or len(escolhidos) == quantos:
            break
        if so_original and trecho.documento.codigo.startswith("chamado-"):
            continue                  # respostas guardadas no dia a dia não entram na prova
        if trecho.documento_id in vistos:
            continue
        vistos.add(trecho.documento_id)
        escolhidos.append(Fonte(trecho.documento.codigo, trecho.titulo, trecho.texto, round(nota, 4)))
    return escolhidos
