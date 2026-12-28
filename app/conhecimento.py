"""Carrega manuais (Markdown) e chamados resolvidos (JSON) para o banco."""
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import AREAS, Documento, Trecho


def ler_manual(caminho: Path) -> dict:
    """Formato: "# Título", "area: fiscal" e uma seção "## ..." por assunto (cada uma vira um trecho)."""
    titulo, area, secoes = caminho.stem, "outros", []
    for linha in caminho.read_text(encoding="utf-8-sig").splitlines():
        if linha.startswith("# "):
            titulo = linha[2:].strip()
        elif linha.lower().startswith("area:"):
            area = linha.split(":", 1)[1].strip().lower()
        elif linha.startswith("## "):
            secoes.append([linha[3:].strip(), []])
        elif secoes:
            secoes[-1][1].append(linha)
    trechos = [(f"{titulo}: {nome}", "\n".join(linhas).strip()) for nome, linhas in secoes]
    trechos = [(t, x) for t, x in trechos if x]
    if area not in AREAS or not trechos:
        raise ValueError(f"Manual inválido: {caminho.name}")
    return {"codigo": caminho.stem, "tipo": "manual", "titulo": titulo, "area": area, "trechos": trechos}


def salvar(db: Session, doc: dict) -> Documento:
    """Cria o documento ou substitui o conteúdo de um com o mesmo código."""
    documento = db.scalar(select(Documento).where(Documento.codigo == doc["codigo"]))
    novos = [(t[:200], x) for t, x in doc["trechos"]]
    if documento is None:
        documento = Documento(codigo=doc["codigo"])
        db.add(documento)
    elif [(t.titulo, t.texto) for t in documento.trechos] == novos and documento.area == doc["area"]:
        return documento                  # nada mudou: mantém os vetores já calculados
    documento.tipo, documento.titulo, documento.area = doc["tipo"], doc["titulo"][:200], doc["area"]
    documento.trechos = [Trecho(ordem=i, titulo=t, texto=x) for i, (t, x) in enumerate(novos)]
    return documento


def carregar_pasta(db: Session, pasta: Path) -> int:
    documentos = [ler_manual(c) for c in sorted((pasta / "manuais").glob("*.md"))]
    for item in json.loads((pasta / "resolvidos.json").read_text(encoding="utf-8")):
        documentos.append({
            "codigo": item["codigo"], "tipo": "resolvido", "titulo": item["titulo"], "area": item["area"],
            "trechos": [(item["titulo"], f"Problema: {item['problema']}\nSolução: {item['solucao']}")],
        })
    for doc in documentos:
        salvar(db, doc)
    db.commit()
    return len(documentos)
