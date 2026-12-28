"""Servidor web: API + painel."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config, models  # noqa: F401  (models registra as tabelas)
from .db import Base, Sessao, engine
from .errors import ErroNegocio
from .fila import Fila
from .ia import obter_provedor
from .routes import api, publico


def criar_app(sessoes=Sessao, iniciar_fila: bool = True) -> FastAPI:
    @asynccontextmanager
    async def ciclo(app: FastAPI):
        if iniciar_fila:
            Base.metadata.create_all(engine)
            app.state.fila.iniciar()
        yield
        app.state.fila.parar()

    app = FastAPI(title="Triagem de chamados com IA", lifespan=ciclo)
    app.state.fila = Fila(sessoes, obter_provedor())

    @app.exception_handler(ErroNegocio)
    async def erro_negocio(_: Request, erro: ErroNegocio):
        return JSONResponse({"detail": erro.mensagem}, status_code=erro.status)

    @app.middleware("http")
    async def cabecalhos(request: Request, call_next):
        resposta = await call_next(request)
        resposta.headers["X-Content-Type-Options"] = "nosniff"
        resposta.headers["X-Frame-Options"] = "DENY"
        resposta.headers["Referrer-Policy"] = "no-referrer"
        if not request.url.path.startswith(("/docs", "/openapi.json", "/redoc")):
            resposta.headers["Content-Security-Policy"] = "default-src 'self'; frame-ancestors 'none'"
        if request.url.path.startswith("/api/"):
            resposta.headers["Cache-Control"] = "no-store"
        return resposta

    app.include_router(publico)
    app.include_router(api)
    if config.PASTA_FRONTEND.is_dir():
        app.mount("/", StaticFiles(directory=config.PASTA_FRONTEND, html=True), name="painel")
    return app


logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
app = criar_app()
