"""Formatos aceitos e devolvidos pela API."""
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Area = Literal["fiscal", "financeiro", "folha", "contabil", "suporte", "outros"]
Urgencia = Literal["baixa", "media", "alta"]


class _Entrada(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    @field_validator("*", mode="before")
    @classmethod
    def sem_nulos(cls, valor):
        # o PostgreSQL não aceita o caractere NUL em texto
        return valor.replace("\x00", "") if isinstance(valor, str) else valor


class Login(_Entrada):
    model_config = ConfigDict(str_strip_whitespace=False, extra="forbid")   # senha vai como digitada
    email: str = Field(max_length=160)
    senha: str = Field(max_length=200)


class NovoChamado(_Entrada):
    solicitante: str = Field(min_length=2, max_length=120)
    empresa: str = Field(min_length=2, max_length=120)
    texto: str = Field(min_length=8, max_length=2000)


class Aprovacao(_Entrada):
    area: Area
    urgencia: Urgencia
    resposta: str = Field(min_length=5, max_length=4000)
    guardar_na_base: bool = False
