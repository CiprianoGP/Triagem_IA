# Triagem de chamados com IA

Sistema que recebe pedidos como *"não consigo emitir a nota"*, separa por **área** e **urgência**,
procura a resposta nos **manuais e chamados já resolvidos** e escreve um **rascunho citando a fonte**.
Uma pessoa revisa e aprova. Roda com um modelo de IA **no próprio computador** (Ollama).

Todos os dados são **fictícios**: o escritório, o sistema "SistemaAurora", os manuais e as empresas.

![Mesa de triagem](docs/img/01-mesa.png)

## Como funciona

1. O chamado entra em uma fila e a análise roda em segundo plano, um por vez.
2. O modelo classifica a área e a urgência.
3. A busca compara o vetor do chamado com o vetor de cada trecho da base (similaridade de cosseno,
   em Python) e separa até 3 trechos.
4. O modelo redige a resposta usando só esses trechos.
5. Uma pessoa corrige o que precisar e aprova. **Nada é enviado sozinho ao cliente.**

### Contra resposta inventada

| Situação | O que o sistema faz |
|---|---|
| Nenhum trecho parecido o bastante | Nem pede a resposta ao modelo; avisa que não achou |
| O modelo diz que os trechos não resolvem | Não mostra rascunho |
| Resposta sem citar fonte, ou citando um trecho que não recebeu | Descarta a resposta |
| Resposta fora do formato pedido | Tenta mais uma vez; depois pede revisão manual |
| Ordem escondida no texto do cliente | O modelo é instruído a ignorar, e a resposta ainda passa por uma pessoa |

Essas barreiras reduzem o risco, mas **não garantem** que o texto esteja certo: o modelo pode citar o
trecho certo e resumir errado. Por isso a aprovação humana é obrigatória.

## Rodar no Windows (PowerShell)

Precisa de **Python 3.12** e **PostgreSQL** instalados. Abra o PowerShell na pasta do projeto.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.exemplo .env
notepad .env
```

No `.env`, preencha `TRIAGEM_PG_SENHA` com a senha do seu PostgreSQL e salve. Depois:

```powershell
.\.venv\Scripts\python.exe -m app.admin preparar
.\.venv\Scripts\python.exe -m uvicorn app.main:app
```

O `preparar` cria o banco, as tabelas, carrega a base e pede o seu e-mail e senha do painel.
Abra <http://127.0.0.1:8000>. Se a porta 8000 estiver ocupada, acrescente `--port 8001`.

Nesse ponto ele está no **modo simulado**: regras por palavra-chave, sem IA. Serve para conhecer o
sistema antes de baixar qualquer modelo.

## Ligar o modelo local

1. Instale o Ollama: <https://ollama.com/download/windows>. Precisa ser a versão **0.31.2 ou mais nova**
   (confira com `ollama --version`).
2. Baixe os dois modelos (cerca de 2,5 GB no total):

```powershell
ollama pull qwen3.5:2b-q4_K_M
ollama pull embeddinggemma
```

3. No `.env`, troque para `TRIAGEM_PROVEDOR=ollama`.
4. Confira e suba o servidor de novo:

```powershell
.\.venv\Scripts\python.exe -m app.admin ia
.\.venv\Scripts\python.exe -m uvicorn app.main:app
```

A base é indexada de novo automaticamente. Chamados já analisados não mudam: use **Analisar de novo**.

| Modelo | Para quê | Download |
|---|---|---|
| `qwen3.5:2b-q4_K_M` | classificar e redigir | ~1,9 GB |
| `embeddinggemma` | vetores da busca | ~0,6 GB |

Atenção ao nome: `qwen3.5:2b`, sem o final, baixa uma versão maior (~2,7 GB).
Sem placa de vídeo dedicada, o modelo roda no processador e cada chamado pode levar de dezenas de
segundos a alguns minutos. Feche programas pesados. Para tentar mais qualidade, troque
`TRIAGEM_MODELO_CHAT` para `qwen3.5:4b` (~3,4 GB, mais lento).

## Medir o acerto

`base/avaliacao.json` tem 28 chamados com área, urgência e documento esperados, incluindo 4 que a base
**não** sabe responder.

```powershell
.\.venv\Scripts\python.exe -m app.avaliar --limite 3   # teste rápido
.\.venv\Scripts\python.exe -m app.avaliar              # completo
```

O resultado também aparece na aba **Indicadores**, ao lado do que você manteve ou corrigiu no uso.
A avaliação usa só a base original, sem as respostas guardadas pelo painel.

**Calibrar a busca:** a avaliação mostra a semelhança do melhor trecho de cada caso. Se os casos sem
resposta na base ficam com notas menores que os outros, suba `TRIAGEM_LIMIAR` para um valor entre os dois.

O modo simulado acerta 23/28 áreas e 22/28 urgências. Isso mede as regras por palavra-chave e serve
apenas de comparação: **um modelo deve fazer melhor que isso para valer o tempo que gasta**.
Os 28 casos foram escritos junto com a base, então o número é otimista em relação ao uso real.

## Testes

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest
```

São 71 testes: 69 rodam só com Python e 2 precisam de um PostgreSQL
(`$env:TRIAGEM_TEST_PG="127.0.0.1:5432:postgres:SUA_SENHA"`; criam e apagam um banco temporário).
O provedor Ollama é testado contra um servidor de mentira que segue o formato da API: isso confere o
código, **não** a qualidade do modelo.

## Organização

```
app/            API (FastAPI), fila, busca, triagem, avaliação
app/ia/         provedores: ollama e simulado (mesma interface)
base/           manuais, chamados resolvidos, exemplos e casos de avaliação
frontend/       painel em HTML, CSS e JavaScript puro
tests/          testes automatizados
docs/           modelo de dados, consultas SQL e imagens
```

![Modelo de dados](docs/img/modelo-er.png)

## Decisões e limitações

- **Busca em Python, sem pgvector:** simples e rápida para centenas de trechos. No Windows o pgvector
  precisa ser compilado. Com dezenas de milhares de trechos, seria o próximo passo.
- **Fila dentro do próprio servidor:** basta para um processo. Com vários, seria preciso uma fila externa.
- **Um único papel de usuário**, sem cadastro pela tela.
- **Sem envio de e-mail ou integração com sistema de chamados:** o resultado é a resposta aprovada.

## Segurança e privacidade

- Com o Ollama, o texto dos chamados não sai do computador.
- O texto do cliente e a resposta do modelo entram na tela como texto, nunca como HTML.
- Senhas guardadas com PBKDF2; login com token e limite de tentativas.
- O painel é para uso local, em `127.0.0.1`. Não exponha na internet sem HTTPS.
- "Guardar na base" grava o texto do chamado: revise antes, para não guardar dado pessoal.
  Com dados reais, seria preciso tratar a LGPD (o que guardar, por quanto tempo e quem vê).
