// A mesa de triagem: fila à esquerda, chamado no meio, fontes à direita.
import { api } from "./api.js";
import { AREAS, SITUACOES, URGENCIAS, dataHora, h } from "./util.js";

const PESO = { alta: 0, media: 1, baixa: 2 };
const FECHADOS = ["respondido", "descartado"];
const PENDENTES = ["na_fila", "analisando"];

// abertos primeiro, por urgência; dentro da mesma urgência, o mais antigo na frente
export function ordenar(chamados) {
  return [...chamados].sort((a, b) =>
    FECHADOS.includes(a.situacao) - FECHADOS.includes(b.situacao) ||
    (PESO[a.urgencia] ?? 3) - (PESO[b.urgencia] ?? 3) || a.id - b.id);
}

export function telaFila(raiz) {
  const lista = h("div", { class: "fila" });
  const centro = h("main", {});
  const lado = h("aside", { class: "fontes", "aria-label": "Fontes consultadas" });
  raiz.append(h("div", { class: "mesa" }, lista, centro, lado));

  let chamados = [];
  let atual = null;
  let assinatura = "";
  let timer = null;
  let ativa = true;

  function desenharLista() {
    lista.replaceChildren(
      h("button", { class: "principal", onclick: novoChamado }, "Registrar chamado"),
      ...ordenar(chamados).map((c) => h("button", {
        class: `item ${c.urgencia ?? ""} ${FECHADOS.includes(c.situacao) ? "fechado" : ""}`,
        "aria-current": c.id === atual ? "true" : null,
        onclick: async () => {
          await abrir(c.id);
          // no celular o chamado fica abaixo da fila
          if (matchMedia("(max-width: 720px)").matches) centro.scrollIntoView();
        },
      },
        h("span", { class: "quem" }, c.empresa),
        h("span", { class: "trecho" }, c.texto),
        h("span", { class: "meta" },
          h("span", {}, c.situacao === "aguardando_revisao" ? AREAS[c.area] : SITUACOES[c.situacao]),
          c.urgencia ? h("span", { class: `urg ${c.urgencia}` }, URGENCIAS[c.urgencia]) : null))),
    );
  }

  async function abrir(id) {
    atual = id;
    desenharLista();
    const c = await api.chamado(id);
    if (atual !== id || !ativa) return;
    assinatura = `${c.id}:${c.situacao}`;
    desenharChamado(c);
  }

  function desenharChamado(c) {
    const cabeca = h("header", {},
      h("h2", {}, `Chamado ${c.id} de ${c.solicitante}`),
      h("p", { class: "meta" }, h("span", {}, c.empresa), h("span", {}, dataHora(c.criado_em)), h("span", {}, SITUACOES[c.situacao])));
    const folha = h("article", { class: "folha" }, cabeca, h("p", { class: "carta relato" }, c.texto));
    centro.replaceChildren(folha);
    desenharFontes(c);

    if (PENDENTES.includes(c.situacao)) {
      folha.append(h("p", { class: "nota", role: "status" },
        "A análise roda em segundo plano. Com um modelo local no processador, pode levar de segundos a alguns minutos."));
      return;
    }
    if (c.situacao === "descartado") return;
    if (c.situacao === "respondido") {
      folha.append(
        h("h3", {}, c.editada ? "Resposta aprovada (com edição)" : "Resposta aprovada (como a IA sugeriu)"),
        h("p", { class: "carta" }, c.resposta_final),
        h("p", { class: "nota" }, `${AREAS[c.area]}, ${URGENCIAS[c.urgencia].toLowerCase()}. Nada é enviado ao cliente por este sistema.`));
      return;
    }

    const escolha = (nome, opcoes, valor) => h("select", { name: nome, required: true },
      h("option", { value: "" }, "Escolha"),
      Object.entries(opcoes).map(([v, rotulo]) => h("option", { value: v, selected: v === valor }, rotulo)));
    const texto = h("textarea", { name: "resposta", class: "carta", rows: 10, required: true, minlength: 5, maxlength: 4000 });
    texto.value = c.resposta_ia ?? "";
    const erro = h("p", { class: "erro-form", role: "alert" });

    const form = h("form", { class: "revisao" },
      c.aviso ? h("p", { class: "aviso" }, c.aviso) : null,
      h("div", { class: "duas" },
        h("label", {}, "Área", escolha("area", AREAS, c.area)),
        h("label", {}, "Urgência", escolha("urgencia", { alta: "Alta", media: "Média", baixa: "Baixa" }, c.urgencia))),
      c.motivo_ia ? h("p", { class: "nota" }, `Por que a IA classificou assim: ${c.motivo_ia}`) : null,
      h("label", {}, c.resposta_ia ? "Rascunho da IA (revise antes de aprovar)" : "Sua resposta", texto),
      h("label", { class: "marcar" }, h("input", { type: "checkbox", name: "guardar" }),
        "Guardar na base para ajudar em chamados parecidos"),
      erro,
      h("div", { class: "acoes" },
        h("button", { class: "principal", type: "submit" }, "Aprovar resposta"),
        h("button", { class: "discreto", type: "button", onclick: () => agir(() => api.reanalisar(c.id), erro) }, "Analisar de novo"),
        h("button", { class: "discreto", type: "button", onclick: () => agir(() => api.descartar(c.id), erro) }, "Descartar")),
      c.modelo_usado ? h("p", { class: "nota" }, `Analisado por ${c.modelo_usado} em ${(c.duracao_ms / 1000).toFixed(1).replace(".", ",")} s.`) : null);
    form.addEventListener("submit", (e) => {
      e.preventDefault();
      const d = new FormData(form);
      agir(() => api.aprovar(c.id, {
        area: d.get("area"), urgencia: d.get("urgencia"), resposta: d.get("resposta"), guardar_na_base: d.has("guardar"),
      }), erro);
    });
    folha.append(form);
  }

  async function agir(acao, erro) {
    erro.textContent = "";
    const botoes = centro.querySelectorAll("button");
    botoes.forEach((b) => { b.disabled = true; });
    try {
      const c = await acao();
      assinatura = `${c.id}:${c.situacao}`;
      desenharChamado(c);
      await atualizar();
    } catch (e) {
      erro.textContent = e.message;
      botoes.forEach((b) => { b.disabled = false; });
    }
  }

  function desenharFontes(c) {
    lado.replaceChildren();
    if (PENDENTES.includes(c.situacao)) return;
    lado.append(h("h2", {}, "Fontes consultadas"));
    if (!c.fontes.length) {
      lado.append(h("p", { class: "nota" }, "Nenhum manual ou chamado resolvido ficou parecido o bastante."));
      return;
    }
    lado.append(...c.fontes.map((f) => h("section", { class: `fonte ${f.citada ? "citada" : ""}` },
      f.citada ? h("span", { class: "carimbo" }, "Citada na resposta") : null,
      h("h3", {}, f.titulo),
      h("p", {}, f.texto),
      h("span", { class: "nota" }, `Semelhança ${f.semelhanca.toFixed(2).replace(".", ",")}`))));
  }

  function novoChamado() {
    const erro = h("p", { class: "erro-form", role: "alert" });
    const form = h("form", {},
      h("h2", {}, "Registrar chamado"),
      h("label", {}, "Quem pediu", h("input", { name: "solicitante", required: true, minlength: 2, maxlength: 120 })),
      h("label", {}, "Empresa", h("input", { name: "empresa", required: true, minlength: 2, maxlength: 120 })),
      h("label", {}, "O que a pessoa escreveu", h("textarea", { name: "texto", rows: 5, required: true, minlength: 8, maxlength: 2000 })),
      h("p", { class: "nota" }, "Use só dados fictícios."),
      erro,
      h("div", { class: "acoes" },
        h("button", { class: "principal", type: "submit" }, "Registrar e analisar"),
        h("button", { type: "button", onclick: () => caixa.close() }, "Cancelar")));
    const caixa = h("dialog", {}, form);
    caixa.addEventListener("close", () => caixa.remove());
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      try {
        const c = await api.criar(Object.fromEntries(new FormData(form)));
        caixa.close();
        chamados.push(c);
        await abrir(c.id);
      } catch (ex) { erro.textContent = ex.message; }
    });
    document.body.append(caixa);
    caixa.showModal();
  }

  async function atualizar() {
    chamados = await api.chamados();
    if (!ativa) return;
    desenharLista();
    if (atual == null && chamados.length) return abrir(ordenar(chamados)[0].id);
    if (!chamados.length) centro.replaceChildren(h("p", { class: "vazio" }, "Nenhum chamado. Registre o primeiro."));
    // só redesenha o chamado aberto se a situação mudou, para não apagar o que você está digitando
    const c = chamados.find((x) => x.id === atual);
    if (c && assinatura && `${c.id}:${c.situacao}` !== assinatura) await abrir(c.id);
  }

  async function ciclo() {
    try { await atualizar(); } catch { /* o próximo ciclo tenta de novo */ }
    if (ativa) timer = setTimeout(ciclo, chamados.some((c) => PENDENTES.includes(c.situacao)) ? 2000 : 8000);
  }
  ciclo();

  return () => { ativa = false; clearTimeout(timer); };
}
