const CHAVE = "triagem.token";
let memoria = null;
const ler = () => { try { return memoria ?? sessionStorage.getItem(CHAVE); } catch { return memoria; } };

export const sessao = {
  token: ler,
  definir(t) { memoria = t; try { sessionStorage.setItem(CHAVE, t); } catch { /* só em memória */ } },
  limpar() { memoria = null; try { sessionStorage.removeItem(CHAVE); } catch { /* idem */ } },
};

let aoExpirar = () => {};
export const quandoExpirar = (fn) => { aoExpirar = fn; };

async function chamar(metodo, caminho, corpo) {
  const headers = {};
  if (corpo !== undefined) headers["Content-Type"] = "application/json";
  if (ler()) headers.Authorization = `Bearer ${ler()}`;
  let r;
  try {
    r = await fetch(`/api${caminho}`, { method: metodo, headers, body: corpo === undefined ? undefined : JSON.stringify(corpo) });
  } catch {
    throw new Error("Não consegui falar com o servidor. Confira se ele está rodando.");
  }
  const dados = await r.json().catch(() => null);
  if (r.ok) return dados;
  if (r.status === 401 && caminho !== "/login") { sessao.limpar(); aoExpirar(); }
  const detalhe = dados?.detail;
  if (typeof detalhe === "string") throw new Error(detalhe);
  if (Array.isArray(detalhe)) throw new Error(`Confira o campo "${detalhe[0]?.loc?.at(-1)}".`);
  throw new Error(`Erro ${r.status}.`);
}

export const api = {
  entrar: (email, senha) => chamar("POST", "/login", { email, senha }),
  chamados: () => chamar("GET", "/chamados"),
  chamado: (id) => chamar("GET", `/chamados/${id}`),
  criar: (dados) => chamar("POST", "/chamados", dados),
  aprovar: (id, dados) => chamar("POST", `/chamados/${id}/aprovar`, dados),
  descartar: (id) => chamar("POST", `/chamados/${id}/descartar`),
  reanalisar: (id) => chamar("POST", `/chamados/${id}/reanalisar`),
  base: () => chamar("GET", "/base"),
  indicadores: () => chamar("GET", "/indicadores"),
  ia: () => chamar("GET", "/ia"),
};
