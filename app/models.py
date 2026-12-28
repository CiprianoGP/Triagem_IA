"""Tabelas do sistema."""
from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

AREAS = ("fiscal", "financeiro", "folha", "contabil", "suporte", "outros")
URGENCIAS = ("baixa", "media", "alta")
SITUACOES = ("na_fila", "analisando", "aguardando_revisao", "respondido", "descartado", "falhou")


def agora() -> datetime:
    return datetime.now(timezone.utc)


def _em(coluna: str, valores) -> CheckConstraint:
    lista = ", ".join(f"'{v}'" for v in valores)
    return CheckConstraint(f"{coluna} IS NULL OR {coluna} IN ({lista})", name=f"ck_{coluna}")


class Usuario(Base):
    __tablename__ = "usuario"
    id: Mapped[int] = mapped_column(primary_key=True)
    nome: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(160), unique=True)
    senha_hash: Mapped[str] = mapped_column(String(200))


class Documento(Base):
    """Um manual ou um chamado já resolvido: a fonte que a resposta pode citar."""
    __tablename__ = "documento"
    __table_args__ = (CheckConstraint("tipo IN ('manual', 'resolvido')", name="ck_tipo"), _em("area", AREAS))
    id: Mapped[int] = mapped_column(primary_key=True)
    codigo: Mapped[str] = mapped_column(String(60), unique=True)
    tipo: Mapped[str] = mapped_column(String(10))
    titulo: Mapped[str] = mapped_column(String(200))
    area: Mapped[str] = mapped_column(String(20))
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    trechos: Mapped[list["Trecho"]] = relationship(back_populates="documento", cascade="all, delete-orphan",
                                                   order_by="Trecho.ordem")


class Trecho(Base):
    """Pedaço de um documento, com o vetor usado na busca."""
    __tablename__ = "trecho"
    id: Mapped[int] = mapped_column(primary_key=True)
    documento_id: Mapped[int] = mapped_column(ForeignKey("documento.id", ondelete="CASCADE"), index=True)
    ordem: Mapped[int] = mapped_column(Integer)
    titulo: Mapped[str] = mapped_column(String(200))
    texto: Mapped[str] = mapped_column(Text)
    vetor: Mapped[list | None] = mapped_column(JSON, nullable=True)
    modelo_vetor: Mapped[str | None] = mapped_column(String(80), nullable=True)
    documento: Mapped[Documento] = relationship(back_populates="trechos")


class Chamado(Base):
    __tablename__ = "chamado"
    __table_args__ = (
        _em("situacao", SITUACOES), _em("area", AREAS), _em("area_ia", AREAS),
        _em("urgencia", URGENCIAS), _em("urgencia_ia", URGENCIAS),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    solicitante: Mapped[str] = mapped_column(String(120))
    empresa: Mapped[str] = mapped_column(String(120))
    texto: Mapped[str] = mapped_column(Text)
    situacao: Mapped[str] = mapped_column(String(20), default="na_fila", index=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)

    # o que a IA disse (a revisão humana não sobrescreve: é com isto que se mede o acerto)
    area_ia: Mapped[str | None] = mapped_column(String(20))
    urgencia_ia: Mapped[str | None] = mapped_column(String(10))
    motivo_ia: Mapped[str | None] = mapped_column(Text)
    resposta_ia: Mapped[str | None] = mapped_column(Text)
    aviso: Mapped[str | None] = mapped_column(Text)
    modelo_usado: Mapped[str | None] = mapped_column(String(80))
    duracao_ms: Mapped[int | None] = mapped_column(Integer)

    # o que a pessoa decidiu
    area: Mapped[str | None] = mapped_column(String(20))
    urgencia: Mapped[str | None] = mapped_column(String(10))
    resposta_final: Mapped[str | None] = mapped_column(Text)
    editada: Mapped[bool | None] = mapped_column(Boolean)
    revisado_por: Mapped[int | None] = mapped_column(ForeignKey("usuario.id"))
    revisado_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    fontes: Mapped[list["ChamadoFonte"]] = relationship(cascade="all, delete-orphan",
                                                        order_by="ChamadoFonte.posicao")


class ChamadoFonte(Base):
    """Trechos entregues ao modelo para um chamado (cópia, para o histórico não mudar)."""
    __tablename__ = "chamado_fonte"
    chamado_id: Mapped[int] = mapped_column(ForeignKey("chamado.id", ondelete="CASCADE"), primary_key=True)
    posicao: Mapped[int] = mapped_column(Integer, primary_key=True)
    codigo: Mapped[str] = mapped_column(String(60))
    titulo: Mapped[str] = mapped_column(String(200))
    texto: Mapped[str] = mapped_column(Text)
    semelhanca: Mapped[float] = mapped_column(Float)
    citada: Mapped[bool] = mapped_column(Boolean, default=False)


class Avaliacao(Base):
    """Resultado de uma rodada contra os chamados de teste com resposta conhecida."""
    __tablename__ = "avaliacao"
    id: Mapped[int] = mapped_column(primary_key=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=agora)
    provedor: Mapped[str] = mapped_column(String(20))
    modelo_chat: Mapped[str] = mapped_column(String(80))
    modelo_embed: Mapped[str] = mapped_column(String(80))
    total: Mapped[int] = mapped_column(Integer)
    resumo: Mapped[dict] = mapped_column(JSON)
    detalhes: Mapped[list] = mapped_column(JSON)
