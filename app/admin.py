"""Comandos de administração:  python -m app.admin preparar | usuario | ia"""
import argparse
import getpass
import json
import sys

from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from . import busca, config, conhecimento, security
from .db import Base, Sessao, criar_banco_se_faltar, engine
from .ia import ErroIA, obter_provedor
from .models import Chamado, Usuario


def criar_usuario(db, nome: str, email: str, senha: str) -> str:
    if len(senha) < 10:
        raise ValueError("A senha precisa ter pelo menos 10 caracteres.")
    usuario = db.scalar(select(Usuario).where(Usuario.email == email.lower()))
    acao = "atualizado" if usuario else "criado"
    if usuario is None:
        usuario = Usuario(email=email.lower())
        db.add(usuario)
    usuario.nome, usuario.senha_hash = nome, security.gerar_hash(senha)
    db.commit()
    return acao


def carregar_exemplos(db) -> int:
    """Chamados fictícios para o painel não começar vazio (só se não houver nenhum)."""
    if db.scalar(select(func.count()).select_from(Chamado)):
        return 0
    exemplos = json.loads((config.PASTA_BASE / "exemplos.json").read_text(encoding="utf-8"))
    db.add_all(Chamado(**e) for e in exemplos)
    db.commit()
    return len(exemplos)


def _pedir_usuario(db) -> None:
    print("\nCrie o seu acesso ao painel.")
    nome = input("Seu nome: ").strip()
    email = input("E-mail: ").strip()
    senha = getpass.getpass("Senha (mínimo 10 caracteres, não aparece enquanto digita): ")
    if senha != getpass.getpass("Repita a senha: "):
        sys.exit("As senhas não são iguais. Rode o comando de novo.")
    if not nome or "@" not in email:
        sys.exit("Informe um nome e um e-mail válidos.")
    try:
        print(f"Usuário {criar_usuario(db, nome, email, senha)}.")
    except ValueError as erro:
        sys.exit(str(erro))


def main() -> None:
    analisador = argparse.ArgumentParser(description="Administração da triagem de chamados")
    analisador.add_argument("comando", choices=["preparar", "usuario", "ia"])
    comando = analisador.parse_args().comando

    if comando == "ia":
        ok, mensagem = obter_provedor().situacao()
        print(("OK: " if ok else "ATENÇÃO: ") + mensagem)
        sys.exit(0 if ok else 1)

    try:
        if criar_banco_se_faltar():
            print(f"Banco '{config.PG_BANCO}' criado no PostgreSQL.")
        Base.metadata.create_all(engine)
    except OperationalError as erro:
        sys.exit("Não consegui conectar no banco. Confira TRIAGEM_PG_SENHA e a porta no arquivo .env.\n"
                 f"Detalhe: {str(erro.orig).strip()[:300]}")

    with Sessao() as db:
        if comando == "usuario":
            _pedir_usuario(db)
            return
        print(f"Documentos na base: {conhecimento.carregar_pasta(db, config.PASTA_BASE)}")
        if not db.scalar(select(func.count()).select_from(Usuario)):
            _pedir_usuario(db)
        novos = carregar_exemplos(db)
        if novos:
            print(f"Chamados de exemplo: {novos}")
        provedor = obter_provedor()
        try:
            print(f"Trechos indexados: {busca.indexar(db, provedor)} ({provedor.modelo_embed})")
        except ErroIA as erro:
            sys.exit(f"A base foi carregada, mas não indexada: {erro}")
    print("\nPronto. Agora rode: python -m uvicorn app.main:app")


if __name__ == "__main__":
    main()
