"""Normalização de texto em português (usada pelo modo simulado)."""
import re
import unicodedata

_PARADAS = set("""a o as os um uma de do da dos das em no na nos nas por para com sem e ou que se eu meu minha
nosso nossa me nao sim ja esta estou estao foi ser ao aos mas como quando onde qual isso esse essa este
voces voce bom boa dia tarde noite ola oi obrigado obrigada favor preciso gostaria consigo consegue""".split())


def sem_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto.lower()) if unicodedata.category(c) != "Mn")


def termos(texto: str) -> list[str]:
    """Palavras úteis, cortadas no 6º caractere para juntar "emitir", "emissão" e "emitida"."""
    palavras = re.findall(r"[a-z0-9]+", sem_acentos(texto))
    return [p[:6] if len(p) > 6 else p for p in palavras if len(p) > 1 and p not in _PARADAS]
