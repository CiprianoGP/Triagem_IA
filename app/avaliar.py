"""Roda os chamados de teste:  python -m app.avaliar [--limite 5]"""
import argparse
import sys

from . import avaliacao, config, conhecimento
from .db import Base, Sessao, engine
from .ia import ErroIA, obter_provedor

_NOMES = {"area": "Área certa", "urgencia": "Urgência certa", "busca": "Busca achou o documento",
          "citacao": "Resposta citou o documento", "recusa": "Calou quando não sabia"}


def main() -> None:
    analisador = argparse.ArgumentParser(description="Mede o acerto da IA")
    analisador.add_argument("--limite", type=int, help="usa só os N primeiros casos")
    limite = analisador.parse_args().limite
    provedor = obter_provedor()
    ok, mensagem = provedor.situacao()
    if not ok:
        sys.exit(mensagem)
    print(mensagem)

    def mostrar(numero, total, d):
        if d["erro"]:
            resultado = f"ERRO: {d['erro']}"
        else:
            marcas = ["área ok" if d["area"] == d["area_esperada"] else f"área {d['area']} (era {d['area_esperada']})",
                      "urgência ok" if d["urgencia"] == d["urgencia_esperada"]
                      else f"urgência {d['urgencia']} (era {d['urgencia_esperada']})"]
            if d["maior_semelhanca"] is not None:
                marcas.append(f"semelhança {d['maior_semelhanca']:.2f}")
            if not d["fonte_esperada"]:
                marcas.append("RESPONDEU SEM TER NA BASE" if d["respondeu"] else "não respondeu (certo)")
            resultado = ", ".join(marcas)
        print(f"[{numero:2}/{total}] {d['segundos']:6.1f}s  {resultado}", flush=True)

    Base.metadata.create_all(engine)
    try:
        with Sessao() as db:
            conhecimento.carregar_pasta(db, config.PASTA_BASE)
            registro = avaliacao.rodar(db, provedor, config.PASTA_BASE / "avaliacao.json", limite, mostrar)
    except ErroIA as erro:
        sys.exit(str(erro))
    print("\nResultado")
    for chave, nome in _NOMES.items():
        r = registro.resumo[chave]
        if r["total"]:
            print(f"  {nome:28} {r['acertos']:3}/{r['total']:<3} {r['percentual']:5.1f}%")
    print(f"  {'Erros':28} {registro.resumo['erros']}")
    print(f"  {'Segundos por chamado':28} {registro.resumo['segundos_por_chamado']}")


if __name__ == "__main__":
    main()
