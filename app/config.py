"""Configuração lida do ambiente e do arquivo .env (que nunca vai para o GitHub)."""
import os
import secrets
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
PASTA_DADOS = RAIZ / "dados"
PASTA_BASE = RAIZ / "base"
PASTA_FRONTEND = RAIZ / "frontend"


def carregar_env(caminho: Path = RAIZ / ".env") -> None:
    """Lê linhas CHAVE=valor. Variáveis já definidas no ambiente têm prioridade."""
    if not caminho.is_file():
        return
    # utf-8-sig: o Bloco de Notas do Windows costuma gravar um BOM no começo do arquivo
    for linha in caminho.read_text(encoding="utf-8-sig").splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        chave, valor = linha.split("=", 1)
        os.environ.setdefault(chave.strip(), valor.strip().strip('"').strip("'"))


carregar_env()


def _env(nome: str, padrao: str = "") -> str:
    return os.environ.get(nome, "").strip() or padrao


# --- banco --------------------------------------------------------------------------------
BANCO = _env("TRIAGEM_BANCO", "sqlite").lower()          # "postgres" ou "sqlite"
PG_HOST = _env("TRIAGEM_PG_HOST", "127.0.0.1")
PG_PORTA = int(_env("TRIAGEM_PG_PORTA", "5432"))
PG_USUARIO = _env("TRIAGEM_PG_USUARIO", "postgres")
PG_SENHA = os.environ.get("TRIAGEM_PG_SENHA", "")
PG_BANCO = _env("TRIAGEM_PG_BANCO", "triagem")

# --- IA -----------------------------------------------------------------------------------
PROVEDOR = _env("TRIAGEM_PROVEDOR", "simulado").lower()  # "ollama" ou "simulado"
OLLAMA_URL = _env("TRIAGEM_OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")
MODELO_CHAT = _env("TRIAGEM_MODELO_CHAT", "qwen3.5:2b-q4_K_M")
MODELO_EMBED = _env("TRIAGEM_MODELO_EMBED", "embeddinggemma")
TEMPO_LIMITE_S = float(_env("TRIAGEM_TEMPO_LIMITE_S", "300"))

# Abaixo desta semelhança o trecho nem é mostrado ao modelo. Cada modelo de vetores tem a
# própria escala: rode a avaliação e ajuste olhando as notas que ela mostra.
LIMIAR = float(_env("TRIAGEM_LIMIAR", "0.30" if PROVEDOR == "ollama" else "0.20"))
TRECHOS_POR_CHAMADO = int(_env("TRIAGEM_TRECHOS", "3"))

# --- login --------------------------------------------------------------------------------
TOKEN_MINUTOS = int(_env("TRIAGEM_TOKEN_MINUTOS", "480"))
PBKDF2_ITERACOES = int(_env("TRIAGEM_PBKDF2_ITERACOES", "600000"))


def segredo_jwt() -> str:
    """Usa TRIAGEM_SEGREDO ou cria um aleatório e guarda em dados/ na primeira execução."""
    definido = _env("TRIAGEM_SEGREDO")
    if definido:
        if len(definido) < 32:
            raise RuntimeError("TRIAGEM_SEGREDO precisa ter pelo menos 32 caracteres.")
        return definido
    arquivo = PASTA_DADOS / "segredo.txt"
    if not arquivo.exists():
        PASTA_DADOS.mkdir(parents=True, exist_ok=True)
        arquivo.write_text(secrets.token_urlsafe(48), encoding="utf-8")
    return arquivo.read_text(encoding="utf-8").strip()
