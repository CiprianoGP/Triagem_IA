"""Rotas da API. Todas exigem login, menos o próprio login."""
from fastapi import APIRouter, Depends, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import busca, conhecimento, schemas, security, triagem
from .db import get_db
from .errors import ErroNegocio
from .ia import ErroIA, obter_provedor
from .models import Avaliacao, Chamado, Documento, Usuario, agora

publico = APIRouter(prefix="/api")
api = APIRouter(prefix="/api", dependencies=[Depends(security.usuario_atual)])


@publico.post("/login")
def login(dados: schemas.Login, request: Request, db: Session = Depends(get_db)):
    chave = security.chave_do_cliente(request, dados.email)
    if security.limitador.bloqueado(chave):
        raise ErroNegocio(429, "Muitas tentativas. Espere alguns minutos.")
    usuario = db.scalar(select(Usuario).where(Usuario.email == dados.email.strip().lower()))
    ok = security.conferir_senha(dados.senha, usuario.senha_hash if usuario else security.HASH_FALSO)
    if not usuario or not ok:
        security.limitador.registrar_falha(chave)
        raise ErroNegocio(401, "E-mail ou senha incorretos.")
    security.limitador.zerar(chave)
    return {"token": security.criar_token(usuario.id), "nome": usuario.nome}


def _resumo(c: Chamado) -> dict:
    return {"id": c.id, "solicitante": c.solicitante, "empresa": c.empresa, "texto": c.texto,
            "situacao": c.situacao, "area": c.area, "urgencia": c.urgencia,
            "criado_em": c.criado_em.isoformat()}


def _completo(c: Chamado) -> dict:
    return {**_resumo(c), "area_ia": c.area_ia, "urgencia_ia": c.urgencia_ia, "motivo_ia": c.motivo_ia,
            "resposta_ia": c.resposta_ia, "resposta_final": c.resposta_final, "aviso": c.aviso,
            "modelo_usado": c.modelo_usado, "duracao_ms": c.duracao_ms, "editada": c.editada,
            "fontes": [{"numero": f.posicao, "codigo": f.codigo, "titulo": f.titulo, "texto": f.texto,
                        "semelhanca": f.semelhanca, "citada": f.citada} for f in c.fontes]}


def _buscar_chamado(db: Session, chamado_id: int) -> Chamado:
    chamado = db.get(Chamado, chamado_id)
    if chamado is None:
        raise ErroNegocio(404, "Chamado não encontrado.")
    return chamado


@api.get("/chamados")
def listar(db: Session = Depends(get_db)):
    chamados = db.scalars(select(Chamado).order_by(Chamado.id.desc()).limit(200)).all()
    return [_resumo(c) for c in chamados]


@api.post("/chamados", status_code=201)
def criar(dados: schemas.NovoChamado, request: Request, db: Session = Depends(get_db)):
    chamado = Chamado(**dados.model_dump())
    db.add(chamado)
    db.commit()
    request.app.state.fila.acordar()
    return _completo(chamado)


@api.get("/chamados/{chamado_id}")
def detalhar(chamado_id: int, db: Session = Depends(get_db)):
    return _completo(_buscar_chamado(db, chamado_id))


@api.post("/chamados/{chamado_id}/aprovar")
def aprovar(chamado_id: int, dados: schemas.Aprovacao, db: Session = Depends(get_db),
            usuario: Usuario = Depends(security.usuario_atual)):
    chamado = _buscar_chamado(db, chamado_id)
    # o navegador manda quebras de linha como \r\n: isso sozinho não é uma edição
    editada = dados.resposta.replace("\r\n", "\n") != (chamado.resposta_ia or "").strip()
    if not triagem.mudar_situacao(
            db, chamado, ("aguardando_revisao", "falhou"), situacao="respondido", area=dados.area,
            urgencia=dados.urgencia, resposta_final=dados.resposta, editada=editada,
            revisado_por=usuario.id, revisado_em=agora()):
        raise ErroNegocio(409, "Este chamado não está esperando revisão.")
    if dados.guardar_na_base:
        titulo = " ".join(chamado.texto.split())[:80]
        conhecimento.salvar(db, {
            "codigo": f"chamado-{chamado.id}", "tipo": "resolvido", "titulo": titulo, "area": dados.area,
            "trechos": [(titulo, f"Problema: {chamado.texto}\nSolução: {dados.resposta}")],
        })
        db.commit()
        try:
            busca.indexar(db, obter_provedor())
        except ErroIA:
            pass                          # a fila indexa assim que o Ollama voltar
    return _completo(chamado)


@api.post("/chamados/{chamado_id}/descartar")
def descartar(chamado_id: int, db: Session = Depends(get_db),
              usuario: Usuario = Depends(security.usuario_atual)):
    chamado = _buscar_chamado(db, chamado_id)
    if not triagem.mudar_situacao(db, chamado, ("na_fila", "aguardando_revisao", "falhou"),
                                  situacao="descartado", revisado_por=usuario.id, revisado_em=agora()):
        raise ErroNegocio(409, "Este chamado não pode ser descartado agora.")
    return _completo(chamado)


@api.post("/chamados/{chamado_id}/reanalisar")
def reanalisar(chamado_id: int, request: Request, db: Session = Depends(get_db)):
    chamado = _buscar_chamado(db, chamado_id)
    # apaga a sugestão anterior: se a nova análise falhar, o rascunho velho não pode parecer novo
    if not triagem.mudar_situacao(db, chamado, ("aguardando_revisao", "falhou"), situacao="na_fila",
                                  area=None, urgencia=None, area_ia=None, urgencia_ia=None, motivo_ia=None,
                                  resposta_ia=None, aviso=None, modelo_usado=None, duracao_ms=None):
        raise ErroNegocio(409, "Só dá para reanalisar um chamado que ainda não foi respondido.")
    chamado.fontes = []
    db.commit()
    request.app.state.fila.acordar()
    return _completo(chamado)


@api.get("/base")
def base(db: Session = Depends(get_db)):
    documentos = db.scalars(select(Documento).order_by(Documento.tipo, Documento.area, Documento.titulo)).all()
    return [{"codigo": d.codigo, "tipo": d.tipo, "titulo": d.titulo, "area": d.area,
             "trechos": [{"titulo": t.titulo, "texto": t.texto} for t in d.trechos]} for d in documentos]


@api.get("/indicadores")
def indicadores(db: Session = Depends(get_db)):
    """Como a IA está indo no uso real, comparando o que ela sugeriu com o que a pessoa decidiu."""
    def contar(*filtros) -> int:
        return db.scalar(select(func.count()).select_from(Chamado).where(*filtros))

    revisados = (Chamado.situacao == "respondido", Chamado.area_ia.is_not(None))
    com_sugestao = (*revisados, Chamado.resposta_ia.is_not(None))
    ultima = db.scalar(select(Avaliacao).order_by(Avaliacao.id.desc()).limit(1))
    return {
        "uso": {
            "revisados": contar(*revisados),
            "area_mantida": contar(*revisados, Chamado.area == Chamado.area_ia),
            "urgencia_mantida": contar(*revisados, Chamado.urgencia == Chamado.urgencia_ia),
            "com_sugestao": contar(*com_sugestao),
            "enviada_sem_editar": contar(*com_sugestao, Chamado.editada.is_(False)),
        },
        "avaliacao": None if ultima is None else {
            "criado_em": ultima.criado_em.isoformat(), "provedor": ultima.provedor,
            "modelo_chat": ultima.modelo_chat, "modelo_embed": ultima.modelo_embed,
            "total": ultima.total, "resumo": ultima.resumo, "detalhes": ultima.detalhes,
        },
    }


@api.get("/ia")
def situacao_ia():
    provedor = obter_provedor()
    ok, mensagem = provedor.situacao()
    return {"provedor": provedor.nome, "modelo": provedor.modelo_chat, "ok": ok, "mensagem": mensagem}
