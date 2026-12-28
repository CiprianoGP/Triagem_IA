from functools import lru_cache

from .. import config
from .base import Classificacao, ErroIA, Fonte, Provedor, Rascunho
from .ollama import ProvedorOllama
from .simulado import ProvedorSimulado


@lru_cache
def obter_provedor() -> Provedor:
    if config.PROVEDOR == "ollama":
        return ProvedorOllama(config.OLLAMA_URL, config.MODELO_CHAT, config.MODELO_EMBED, config.TEMPO_LIMITE_S)
    if config.PROVEDOR == "simulado":
        return ProvedorSimulado()
    raise RuntimeError(f"TRIAGEM_PROVEDOR desconhecido: {config.PROVEDOR} (use ollama ou simulado)")
