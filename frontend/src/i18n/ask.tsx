import type { ReactNode } from "react";

/** A covered company, as the question templates need it. */
type Co = { ticker: string; name: string; of: string };

const ofPt = (c: Co) => `${c.of} ${c.name}`;
// "Petrobras'" and "Itaú's": English possessive.
const ofEn = (c: Co) => (c.name.endsWith("s") ? `${c.name}'` : `${c.name}'s`);
const isBank = (c: Co) => c.ticker === "ITUB4";

function Kbd({ children }: { children: string }) {
  return <kbd className="num border border-line-strong px-1 text-[0.75rem] text-ink">{children}</kbd>;
}

function Tag({ children }: { children: string }) {
  return <span className="num bg-accent-soft px-1 text-[0.75rem] font-medium text-accent">{children}</span>;
}

const N = ({ children }: { children: string }) => <span className="num text-ink">{children}</span>;
const B = ({ children }: { children: string }) => <b className="font-medium text-ink">{children}</b>;

const pt = {
  modes: {
    ask: { label: "Perguntar", hint: "Documentos e números da CVM · 1 chamada ao LLM" },
    agent: { label: "Agente", hint: "Cotação, múltiplos, contas e comparações · 2 a 4 chamadas" },
  },
  examples: {
    ask: [
      "Qual foi o lucro líquido da Petrobras no 4T25?",
      "Como evoluiu a carteira de crédito do Itaú no 2T26?",
      "A Vale anunciou recompra de ações em 2026?",
    ],
    agent: [
      "Qual o P/L da Petrobras?",
      "Qual foi a margem líquida da WEG no 3T26?",
      "O P/L da Petrobras está acima ou abaixo do da Vale?",
    ],
  },
  examplesFor: (mode: "ask" | "agent", c: Co, quarter: string, previous: string): string[] =>
    mode === "ask"
      ? [
          `Qual foi o lucro líquido ${ofPt(c)} no ${quarter}?`,
          isBank(c)
            ? `Como evoluiu a carteira de crédito ${ofPt(c)} no ${quarter}?`
            : `Qual foi a receita líquida ${ofPt(c)} no ${quarter}?`,
          `${c.name} divulgou algum fato relevante em 20${quarter.slice(-2)}?`,
        ]
      : [
          `Qual o P/L ${ofPt(c)}?`,
          isBank(c) ? `Qual o dividend yield ${ofPt(c)}?` : `Qual foi a margem líquida ${ofPt(c)} no ${quarter}?`,
          `Quanto o lucro ${ofPt(c)} variou do ${previous} para o ${quarter}?`,
        ],
  commands: {
    groups: { mode: "Modo", company: "Empresa", templates: "Perguntas prontas" },
    ask: { name: "perguntar", describe: "Modo Perguntar: documentos e números da CVM" },
    agent: { name: "agente", describe: "Modo Agente: cotação, múltiplos, contas e comparações" },
    company: (name: string) => `${name}: sugestões e perguntas prontas sobre ela`,
    profit: { name: "lucro", question: (c: Co, q: string) => `Qual foi o lucro líquido ${ofPt(c)} no ${q}?` },
    revenue: {
      name: "receita",
      question: (c: Co, q: string) =>
        isBank(c)
          ? `Como evoluiu a carteira de crédito ${ofPt(c)} no ${q}?`
          : `Qual foi a receita líquida ${ofPt(c)} no ${q}?`,
    },
    facts: {
      name: "fatos",
      question: (c: Co, q: string) => `${c.name} divulgou algum fato relevante em 20${q.slice(-2)}?`,
    },
    margin: { name: "margem", question: (c: Co, q: string) => `Qual foi a margem líquida ${ofPt(c)} no ${q}?` },
    pe: { name: "pl", question: (c: Co) => `Qual o P/L ${ofPt(c)}?` },
    dy: { name: "dy", question: (c: Co) => `Qual o dividend yield ${ofPt(c)}?` },
    compare: {
      name: "comparar",
      question: (c: Co, other: Co) => `O P/L ${ofPt(c)} está acima ou abaixo do ${ofPt(other)}?`,
    },
    menu: "Comandos",
    keys: "↑↓ escolhe · ↵ usa · esc fecha",
    none: "Nenhum comando com esse nome.",
  },
  form: {
    eyebrow: "Terminal de perguntas · B3",
    title: "Pergunte sobre Petrobras, Vale, Itaú, WEG e Ambev",
    lead: "Respostas com a fonte de cada número: documentos e demonstrações enviados à CVM.",
    mode: "Modo",
    companies: "Empresas",
    companiesFull: "Empresas cobertas · escolha uma para ver sugestões",
    byCompany: "Sugestões por empresa",
    docs: "Docs",
    statement: "Balanço",
    lastFiling: (date: string) => `Último documento: ${date}`,
    query: "Consulta",
    agent: "Agente",
    focus: "foca e abre comandos",
    send: "envia",
    question: "Pergunta",
    placeholder: "qual foi a receita da Ambev no 3T26?  ( / para comandos )",
    thinking: "Pensando…",
    submit: "Enviar",
    suggestions: "Sugestões",
    clickToUse: "clique para usar",
  },
  page: {
    searching: "Buscando nos documentos e nos números da CVM…",
    cancel: "Cancelar",
  },
  howto: {
    title: "Como usar",
    show: "Mostrar",
    hide: "Ocultar",
    steps: [
      {
        title: "Escolha a empresa",
        body: (
          <>
            Os cartões mostram as cinco empresas cobertas, quantos documentos de cada uma já entram nas buscas e o
            último trimestre com balanço. Clicar num cartão troca as sugestões por perguntas sobre ela.
          </>
        ) as ReactNode,
      },
      {
        title: "Escolha o modo",
        body: (
          <>
            <B>Perguntar</B> busca nos documentos e nos números enviados à CVM, com uma chamada ao modelo.{" "}
            <B>Agente</B> também consulta cotações, calcula múltiplos (P/L, dividend yield) e compara empresas;
            mostra cada passo e usa de 2 a 4 chamadas.
          </>
        ) as ReactNode,
      },
      {
        title: "Pergunte com período",
        body: (
          <>
            Diga a empresa e o período: <N>3T26</N>, <N>2025</N>. <Kbd>/</Kbd> no início do campo abre os comandos
            (<N>/lucro</N>, <N>/pl</N>, <N>/agente</N>…); <Kbd>↵</Kbd> envia.
          </>
        ) as ReactNode,
      },
      {
        title: "Confira a fonte",
        body: (
          <>
            Cada número vem com uma marca: <Tag>F1</Tag> número das demonstrações, <Tag>P1</Tag> trecho de documento
            (abre o PDF na página), <Tag>M1</Tag> cotação, <Tag>I1</Tag> reação do preço, <Tag>R1</Tag> rede do
            mercado, <Tag>E1</Tag> evento macro, <Tag>C1</Tag> cálculo. Clique na marca para ver a fonte.
          </>
        ) as ReactNode,
      },
    ],
    note: "Cada pessoa tem um limite diário de perguntas, e o contador no topo mostra a cota do modelo para hoje. As cotações são de fim de dia. As respostas não são recomendação de investimento.",
  },
};

const en: typeof pt = {
  modes: {
    ask: { label: "Ask", hint: "CVM filings and figures · 1 LLM call" },
    agent: { label: "Agent", hint: "Quotes, multiples, math and comparisons · 2 to 4 calls" },
  },
  examples: {
    ask: [
      "What was Petrobras' net income in 4Q25?",
      "How did Itaú's loan book change in 2Q26?",
      "Did Vale announce a share buyback in 2026?",
    ],
    agent: [
      "What is Petrobras' P/E?",
      "What was WEG's net margin in 3Q26?",
      "Is Petrobras' P/E above or below Vale's?",
    ],
  },
  examplesFor: (mode, c, quarter, previous) =>
    mode === "ask"
      ? [
          `What was ${ofEn(c)} net income in ${quarter}?`,
          isBank(c) ? `How did ${ofEn(c)} loan book change in ${quarter}?` : `What was ${ofEn(c)} net revenue in ${quarter}?`,
          `Did ${c.name} disclose any material fact in 20${quarter.slice(-2)}?`,
        ]
      : [
          `What is ${ofEn(c)} P/E?`,
          isBank(c) ? `What is ${ofEn(c)} dividend yield?` : `What was ${ofEn(c)} net margin in ${quarter}?`,
          `How much did ${ofEn(c)} net income change from ${previous} to ${quarter}?`,
        ],
  commands: {
    groups: { mode: "Mode", company: "Company", templates: "Ready questions" },
    ask: { name: "ask", describe: "Ask mode: CVM filings and figures" },
    agent: { name: "agent", describe: "Agent mode: quotes, multiples, math and comparisons" },
    company: (name) => `${name}: suggestions and ready questions about it`,
    profit: { name: "profit", question: (c, q) => `What was ${ofEn(c)} net income in ${q}?` },
    revenue: {
      name: "revenue",
      question: (c, q) =>
        isBank(c) ? `How did ${ofEn(c)} loan book change in ${q}?` : `What was ${ofEn(c)} net revenue in ${q}?`,
    },
    facts: { name: "facts", question: (c, q) => `Did ${c.name} disclose any material fact in 20${q.slice(-2)}?` },
    margin: { name: "margin", question: (c, q) => `What was ${ofEn(c)} net margin in ${q}?` },
    pe: { name: "pe", question: (c) => `What is ${ofEn(c)} P/E?` },
    dy: { name: "dy", question: (c) => `What is ${ofEn(c)} dividend yield?` },
    compare: { name: "compare", question: (c, other) => `Is ${ofEn(c)} P/E above or below ${ofEn(other)}?` },
    menu: "Commands",
    keys: "↑↓ choose · ↵ use · esc close",
    none: "No command by that name.",
  },
  form: {
    eyebrow: "Question terminal · B3",
    title: "Ask about Petrobras, Vale, Itaú, WEG and Ambev",
    lead: "Every number comes with its source: filings and financial statements sent to CVM.",
    mode: "Mode",
    companies: "Companies",
    companiesFull: "Covered companies · pick one for suggestions",
    byCompany: "Suggestions by company",
    docs: "Docs",
    statement: "Statement",
    lastFiling: (date) => `Latest filing: ${date}`,
    query: "Query",
    agent: "Agent",
    focus: "focuses and opens commands",
    send: "sends",
    question: "Question",
    placeholder: "what was Ambev's revenue in 3Q26?  ( / for commands )",
    thinking: "Thinking…",
    submit: "Send",
    suggestions: "Suggestions",
    clickToUse: "click to use",
  },
  page: {
    searching: "Searching CVM filings and figures…",
    cancel: "Cancel",
  },
  howto: {
    title: "How to use",
    show: "Show",
    hide: "Hide",
    steps: [
      {
        title: "Pick a company",
        body: (
          <>
            The cards show the five covered companies, how many of each one's filings are searchable and the latest
            quarter with statements. Clicking a card turns the suggestions into questions about it.
          </>
        ),
      },
      {
        title: "Pick a mode",
        body: (
          <>
            <B>Ask</B> searches the filings and figures sent to CVM, with one call to the model. <B>Agent</B> also
            fetches quotes, works out multiples (P/E, dividend yield) and compares companies; it shows every step
            and takes 2 to 4 calls.
          </>
        ),
      },
      {
        title: "Name the period",
        body: (
          <>
            Say the company and the period: <N>3Q26</N>, <N>2025</N>. <Kbd>/</Kbd> at the start of the field opens
            the commands (<N>/profit</N>, <N>/pe</N>, <N>/agent</N>…); <Kbd>↵</Kbd> sends.
          </>
        ),
      },
      {
        title: "Check the source",
        body: (
          <>
            Every number carries a tag: <Tag>F1</Tag> a statement figure, <Tag>P1</Tag> a filing passage (opens the
            PDF at the page), <Tag>M1</Tag> a quote, <Tag>I1</Tag> a price reaction, <Tag>R1</Tag> the market
            network, <Tag>E1</Tag> a macro event, <Tag>C1</Tag> a calculation. Click the tag to see the source.
          </>
        ),
      },
    ],
    note: "Each person has a daily question limit, and the counter at the top shows the model's quota for today. Quotes are end of day. Answers are not investment advice.",
  },
};

export const ask = { pt, en };
