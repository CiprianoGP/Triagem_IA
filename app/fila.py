"""Um trabalhador que analisa um chamado por vez.

No processador, um modelo local pode levar dezenas de segundos. Por isso o pedido volta na hora
e a análise acontece aqui; uma por vez, para não estourar a memória.
"""
import logging
import threading

from sqlalchemy import select, update

from . import busca, triagem
from .models import Chamado

log = logging.getLogger("triagem.fila")


class Fila:
    def __init__(self, sessoes, provedor, intervalo: float = 1.0):
        self.sessoes, self.provedor, self.intervalo = sessoes, provedor, intervalo
        self._acordar, self._parar = threading.Event(), threading.Event()
        self._thread: threading.Thread | None = None

    def recuperar_interrompidos(self) -> None:
        """Se o programa fechou no meio de uma análise, o chamado volta para a fila."""
        with self.sessoes() as db:
            db.execute(update(Chamado).where(Chamado.situacao == "analisando").values(situacao="na_fila"))
            db.commit()

    def processar_pendentes(self) -> int:
        feitos = 0
        while not self._parar.is_set():
            with self.sessoes() as db:
                chamado = db.scalar(select(Chamado).where(Chamado.situacao == "na_fila").order_by(Chamado.id))
                if chamado is None:
                    return feitos
                try:
                    triagem.processar(db, self.provedor, chamado)
                except Exception:          # um chamado problemático não pode travar a fila
                    log.exception("Falha ao analisar o chamado %s", chamado.id)
                    db.rollback()
                    chamado.situacao = "falhou"
                    chamado.aviso = "Erro inesperado na análise. Veja o terminal do servidor."
                    db.commit()
                feitos += 1
        return feitos

    def _rodar(self) -> None:
        while not self._parar.is_set():
            self._acordar.clear()
            try:
                with self.sessoes() as db:
                    busca.indexar(db, self.provedor)
                self.processar_pendentes()
            except Exception as erro:      # Ollama fechado, banco fora do ar: tenta de novo depois
                log.warning("Fila parada por enquanto: %s", erro)
                self._parar.wait(10)
            self._acordar.wait(self.intervalo)

    def iniciar(self) -> None:
        self.recuperar_interrompidos()
        self._thread = threading.Thread(target=self._rodar, name="fila-triagem", daemon=True)
        self._thread.start()

    def acordar(self) -> None:
        self._acordar.set()

    def parar(self) -> None:
        self._parar.set()
        self._acordar.set()
        if self._thread:
            self._thread.join(timeout=5)
