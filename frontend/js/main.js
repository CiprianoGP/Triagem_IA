import { api, quandoExpirar, sessao } from "./api.js";
import { telaFila } from "./fila.js";
import { telaBase, telaIndicadores } from "./paginas.js";
import { h } from "./util.js";

const app = document.getElementById("app");
const TELAS = { fila: ["Fila", telaFila], base: ["Base", telaBase], indicadores: ["Indicadores", telaIndicadores] };
let desmontar = null;

function telaLogin() {
  desmontar?.();
  desmontar = null;
  document.querySelectorAll("dialog").forEach((d) => d.remove());
  const erro = h("p", { class: "erro-form", role: "alert" });
  const form = h("form", { class: "entrar" },
    h("h1", {}, "Triagem de chamados"),
    h("label", {}, "E-mail", h("input", { name: "email", type: "email", required: true, autocomplete: "username" })),
    h("label", {}, "Senha", h("input", { name: "senha", type: "password", required: true, autocomplete: "current-password" })),
    erro,
    h("button", { class: "principal", type: "submit" }, "Entrar"));
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const r = await api.entrar(form.email.value, form.senha.value);
      sessao.definir(r.token);
      mostrar("fila");
    } catch (ex) { erro.textContent = ex.message; }
  });
  app.replaceChildren(form);
}

function mostrar(nome) {
  desmontar?.();
  const faixa = h("div", { class: "faixa", role: "status" }, "Conferindo a IA...");
  app.replaceChildren(
    h("header", { class: "topo" },
      h("h1", {}, "Triagem de chamados"),
      h("nav", {}, Object.entries(TELAS).map(([id, [rotulo]]) =>
        h("button", { "aria-current": id === nome ? "page" : null, onclick: () => mostrar(id) }, rotulo))),
      h("button", { onclick: () => { sessao.limpar(); telaLogin(); } }, "Sair")),
    faixa);
  desmontar = TELAS[nome][1](app) ?? null;
  api.ia().then((s) => {
    faixa.textContent = s.mensagem;
    faixa.classList.toggle("erro", !s.ok);
  }).catch(() => faixa.remove());
}

quandoExpirar(telaLogin);
if (sessao.token()) mostrar("fila"); else telaLogin();
