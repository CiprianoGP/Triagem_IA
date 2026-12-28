"""O que qualquer provedor de IA precisa saber fazer. Trocar de provedor é trocar uma classe."""
from dataclasses import dataclass


class ErroIA(Exception):
    """Falha do provedor, com uma mensagem que a pessoa consegue resolver."""


@dataclass
class Classificacao:
    area: str
    urgencia: str
    motivo: str


@dataclass
class Rascunho:
    tem_resposta: bool
    resposta: str
    fontes: list[int]        # números (1, 2, 3...) dos trechos usados


@dataclass
class Fonte:
    codigo: str
    titulo: str
    texto: str
    semelhanca: float


class Provedor:
    nome: str
    modelo_chat: str
    modelo_embed: str

    def vetores(self, textos: list[str], tipo: str) -> list[list[float]]:
        """tipo: "documento" (ao indexar) ou "consulta" (ao buscar)."""
        raise NotImplementedError

    def classificar(self, texto: str) -> Classificacao:
        raise NotImplementedError

    def redigir(self, texto: str, fontes: list[Fonte]) -> Rascunho:
        raise NotImplementedError

    def situacao(self) -> tuple[bool, str]:
        raise NotImplementedError
