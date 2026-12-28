// Todo texto vindo da API entra na tela por textContent (nunca innerHTML): o relato do cliente
// e a resposta do modelo são texto não confiável.
export function h(tag, attrs = {}, ...filhos) {
  const el = document.createElement(tag);
  for (const [chave, valor] of Object.entries(attrs || {})) {
    if (valor === false || valor == null) continue;
    if (chave === "class") el.className = valor;
    else if (chave.startsWith("on")) el.addEventListener(chave.slice(2), valor);
    else el.setAttribute(chave, valor === true ? "" : valor);
  }
  for (const filho of filhos.flat(Infinity)) {
    if (filho == null || filho === false) continue;
    el.append(filho.nodeType ? filho : document.createTextNode(String(filho)));
  }
  return el;
}

export const AREAS = { fiscal: "Fiscal", financeiro: "Financeiro", folha: "Folha", contabil: "Contábil", suporte: "Suporte", outros: "Outros" };
export const URGENCIAS = { alta: "Urgência alta", media: "Urgência média", baixa: "Urgência baixa" };
export const SITUACOES = { na_fila: "Na fila", analisando: "A IA está lendo", aguardando_revisao: "Para revisar", respondido: "Respondido", descartado: "Descartado", falhou: "A análise falhou" };

const formato = new Intl.DateTimeFormat("pt-BR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
// o SQLite devolve a data sem fuso; ela está em UTC
export const dataHora = (iso) => formato.format(new Date(/Z|[+-]\d\d:\d\d$/.test(iso) ? iso : `${iso}Z`)).replace(",", "");
