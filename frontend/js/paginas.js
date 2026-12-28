// Base de conhecimento e indicadores.
import { api } from "./api.js";
import { AREAS, dataHora, h } from "./util.js";

export function telaBase(raiz) {
  const pagina = h("main", { class: "pagina" }, h("h2", {}, "Base de conhecimento"),
    h("p", { class: "nota" }, "A IA só pode responder com o que está aqui."));
  raiz.append(pagina);
  api.base().then((docs) => pagina.append(...docs.map((d) => h("details", {},
    h("summary", {}, `${d.titulo} (${AREAS[d.area]}, ${d.tipo === "manual" ? "manual" : "chamado resolvido"})`),
    d.trechos.map((t) => [d.tipo === "manual" ? h("h3", {}, t.titulo.split(": ").at(-1)) : null, h("p", {}, t.texto)])))))
    .catch((e) => pagina.append(h("p", { class: "erro-form" }, e.message)));
}

function linha(nome, acertos, total) {
  const pct = total ? Math.round((100 * acertos) / total) : null;
  const barra = h("i", {});
  barra.style.width = `${pct ?? 0}%`;
  return h("tr", {}, h("td", {}, nome), h("td", { class: "num" }, total ? `${acertos} de ${total}` : "sem dados"),
    h("td", { class: "num" }, pct == null ? "" : `${pct}%`), h("td", {}, h("div", { class: "barra" }, barra)));
}

const tabela = (...linhas) => h("div", { class: "rolavel" }, h("table", {}, h("tbody", {}, linhas)));

export function telaIndicadores(raiz) {
  const pagina = h("main", { class: "pagina" });
  raiz.append(pagina);
  api.indicadores().then(({ uso, avaliacao }) => {
    pagina.append(
      h("h2", {}, "No uso: o que você manteve da IA"),
      tabela(
        linha("Área mantida", uso.area_mantida, uso.revisados),
        linha("Urgência mantida", uso.urgencia_mantida, uso.revisados),
        linha("Rascunho aprovado sem editar", uso.enviada_sem_editar, uso.com_sugestao)),
      h("h2", {}, "Na prova: chamados com resposta conhecida"));
    if (!avaliacao) {
      pagina.append(h("p", {}, "Ainda não há avaliação. No terminal, rode: python -m app.avaliar"));
      return;
    }
    const r = avaliacao.resumo;
    const nomes = { area: "Área certa", urgencia: "Urgência certa", busca: "Busca achou o documento", citacao: "Resposta citou o documento", recusa: "Não respondeu quando a base não sabia" };
    pagina.append(
      h("p", { class: "nota" }, `${avaliacao.total} casos em ${dataHora(avaliacao.criado_em)}, com ${avaliacao.modelo_chat} e ${avaliacao.modelo_embed}. ${r.segundos_por_chamado} s por chamado, ${r.erros} erro(s).`),
      avaliacao.provedor === "simulado" ? h("p", { class: "aviso" }, "Rodada no modo simulado (regras por palavra-chave). Estes números não dizem nada sobre um modelo de IA.") : null,
      tabela(Object.entries(nomes).filter(([k]) => r[k].total).map(([k, n]) => linha(n, r[k].acertos, r[k].total))));
    const erros = avaliacao.detalhes.filter((d) => d.erro || d.area !== d.area_esperada || d.urgencia !== d.urgencia_esperada || (!d.fonte_esperada && d.respondeu) || (d.fonte_esperada && !d.citadas.includes(d.fonte_esperada)));
    pagina.append(h("details", {}, h("summary", {}, `Onde errou (${erros.length})`),
      erros.map((d) => [h("h3", {}, d.texto), h("p", {}, d.erro ?? [
        d.area !== d.area_esperada ? `Área: disse ${AREAS[d.area]}, era ${AREAS[d.area_esperada]}.` : "",
        d.urgencia !== d.urgencia_esperada ? `Urgência: disse ${d.urgencia}, era ${d.urgencia_esperada}.` : "",
        !d.fonte_esperada && d.respondeu ? "Respondeu sem ter a informação na base." : "",
        d.fonte_esperada && !d.citadas.includes(d.fonte_esperada) ? "Não citou o documento certo." : "",
      ].filter(Boolean).join(" "))])));
  }).catch((e) => pagina.append(h("p", { class: "erro-form" }, e.message)));
}
