"""Login do painel: senha com PBKDF2 + token JWT, e um limitador de tentativas."""
import base64
import hashlib
import hmac
import secrets
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from . import config
from .db import get_db
from .errors import ErroNegocio
from .models import Usuario

_ALGORITMO = "HS256"
_esquema = HTTPBearer(auto_error=False)


# --- senha --------------------------------------------------------------------------------
def gerar_hash(senha: str) -> str:
    sal = secrets.token_bytes(16)
    n = config.PBKDF2_ITERACOES
    derivado = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), sal, n)
    return f"pbkdf2_sha256${n}${base64.b64encode(sal).decode()}${base64.b64encode(derivado).decode()}"


def conferir_senha(senha: str, hash_guardado: str) -> bool:
    try:
        _, n, sal_b64, hash_b64 = hash_guardado.split("$")
        derivado = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), base64.b64decode(sal_b64), int(n))
        return hmac.compare_digest(derivado, base64.b64decode(hash_b64))
    except (ValueError, TypeError):
        return False


# Hash de mentira, conferido quando o e-mail não existe: assim o tempo de resposta
# é o mesmo e ninguém descobre quais e-mails estão cadastrados.
HASH_FALSO = "pbkdf2_sha256$1$AAAAAAAAAAAAAAAAAAAAAA==$AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA="


# --- token --------------------------------------------------------------------------------
def criar_token(usuario_id: int) -> str:
    agora = datetime.now(timezone.utc)
    carga = {"sub": str(usuario_id), "iat": agora, "exp": agora + timedelta(minutes=config.TOKEN_MINUTOS)}
    return jwt.encode(carga, config.segredo_jwt(), algorithm=_ALGORITMO)


def usuario_atual(
    credenciais: HTTPAuthorizationCredentials | None = Depends(_esquema),
    db: Session = Depends(get_db),
) -> Usuario:
    if credenciais is None:
        raise ErroNegocio(401, "Entre para continuar.")
    try:
        # algorithms=[...] fixo: recusa tokens "alg=none" ou assinados com outro algoritmo
        carga = jwt.decode(credenciais.credentials, config.segredo_jwt(), algorithms=[_ALGORITMO])
        usuario = db.get(Usuario, int(carga["sub"]))
    except (jwt.PyJWTError, KeyError, ValueError):
        usuario = None
    if usuario is None:
        raise ErroNegocio(401, "Sessão inválida ou expirada. Entre de novo.")
    return usuario


# --- limitador de tentativas de login ---------------------------------------------------------
class LimitadorLogin:
    """Bloqueia depois de N falhas seguidas na janela. Fica na memória (basta para um servidor só)."""

    def __init__(self, maximo: int = 5, janela_s: int = 600):
        self.maximo, self.janela_s = maximo, janela_s
        self._falhas: dict[str, deque[float]] = defaultdict(deque)

    def _limpar(self, chave: str, agora: float) -> deque:
        fila = self._falhas[chave]
        while fila and agora - fila[0] > self.janela_s:
            fila.popleft()
        return fila

    def bloqueado(self, chave: str, agora: float | None = None) -> bool:
        agora = time.monotonic() if agora is None else agora
        return len(self._limpar(chave, agora)) >= self.maximo

    def registrar_falha(self, chave: str, agora: float | None = None) -> None:
        agora = time.monotonic() if agora is None else agora
        self._limpar(chave, agora).append(agora)

    def zerar(self, chave: str) -> None:
        self._falhas.pop(chave, None)


limitador = LimitadorLogin()


def chave_do_cliente(request: Request, email: str) -> str:
    ip = request.client.host if request.client else "?"
    return f"{ip}|{email.lower()}"
