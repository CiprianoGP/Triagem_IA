"""Modo simulado: regras por palavra-chave, sem nenhum modelo.

Serve para testar o sistema inteiro em qualquer máquina e para os testes automatizados.
NÃO é inteligência artificial e os números de acerto dele não dizem nada sobre um modelo.
"""
import hashlib
import math

from ..textos import sem_acentos, termos
from .base import Classificacao, Fonte, Provedor, Rascunho

_DIMENSOES = 512

_AREAS = {
    "fiscal": ("nota", "nf", "nfe", "nfse", "danfe", "xml", "imposto", "guia", "rejei", "certificado", "cfop"),
    "financeiro": ("boleto", "pagamento", "cobranc", "concilia", "extrato", "banco", "mensalidade", "reembolso"),
    "folha": ("folha", "holerite", "ferias", "admiss", "rescis", "salario", "ponto", "funcionari", "beneficio"),
    "contabil": ("balancete", "balanco", "dre", "contabil", "fechamento", "lancamento", "documentos do mes"),
    "suporte": ("sistema", "senha", "login", "acesso", "travou", "lento", "impressora", "erro 500", "tela",
                "computador", "internet"),
}
_ALTA = ("urgente", "hoje", "amanha", "parado", "parada", "travou", "ninguem", "multa", "vence", "atrasad")
_BAIXA = ("duvida", "quando puder", "sem pressa", "gostaria de saber", "como faco", "como funciona")


class ProvedorSimulado(Provedor):
    nome = "simulado"
    modelo_chat = "regras"
    modelo_embed = "palavras-512"

    def vetores(self, textos: list[str], tipo: str) -> list[list[float]]:
        resultado = []
        for texto in textos:
            vetor = [0.0] * _DIMENSOES
            for termo in termos(texto):
                posicao = int.from_bytes(hashlib.sha256(termo.encode()).digest()[:4], "big") % _DIMENSOES
                vetor[posicao] += 1.0
            norma = math.sqrt(sum(v * v for v in vetor)) or 1.0
            resultado.append([v / norma for v in vetor])
        return resultado

    def classificar(self, texto: str) -> Classificacao:
        limpo = sem_acentos(texto)
        pontos = {area: sum(p in limpo for p in palavras) for area, palavras in _AREAS.items()}
        area = max(pontos, key=pontos.get)
        if pontos[area] == 0:
            area = "outros"
        if any(p in limpo for p in _ALTA):
            urgencia = "alta"
        elif any(p in limpo for p in _BAIXA):
            urgencia = "baixa"
        else:
            urgencia = "media"
        return Classificacao(area, urgencia, "Classificado por palavras-chave (modo simulado).")

    def redigir(self, texto: str, fontes: list[Fonte]) -> Rascunho:
        if not fontes:
            return Rascunho(False, "", [])
        return Rascunho(True, f"Olá! Sobre o seu chamado, a orientação é:\n\n{fontes[0].texto}", [1])

    def situacao(self) -> tuple[bool, str]:
        return True, "Modo simulado: respostas por palavra-chave, sem modelo de IA."
