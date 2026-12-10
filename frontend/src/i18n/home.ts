const pt = {
  pipeline: [
    {
      step: "Coleta",
      body: "Todo dia, o sistema baixa dos dados abertos da CVM os documentos que as empresas enviam (fatos relevantes, press-releases, relatórios) e as demonstrações trimestrais e anuais (ITR e DFP).",
    },
    {
      step: "Indexação",
      body: "Cada PDF é lido, dividido em trechos e transformado em vetores, para que a busca encontre o trecho certo pelo sentido da pergunta, não só pelas palavras.",
    },
    {
      step: "Resposta",
      body: "Para cada pergunta, os trechos e números mais relevantes vão para o modelo de linguagem, que responde citando cada fonte. Sem fonte válida, ele diz que não encontrou.",
    },
  ],
  modes: [
    {
      name: "Perguntar",
      cost: "1 chamada ao modelo",
      body: "Para o que está nos documentos e nos balanços: lucro, receita, dívida, fatos relevantes, guidance.",
      example: "Qual foi o lucro líquido da Petrobras no 3T26?",
    },
    {
      name: "Agente",
      cost: "2 a 4 chamadas",
      body: "Para o que precisa juntar fontes ou fazer contas: cotação, P/L, dividend yield, margens, comparações entre empresas.",
      example: "O P/L da Petrobras está acima ou abaixo do da Vale?",
    },
  ],
  guide: {
    "/": {
      tab: "Início",
      what: "Esta página: o que a plataforma faz, como ela responde e quais empresas cobre.",
      how: ["Comece aqui para ver as empresas cobertas e quantos documentos de cada uma já entram nas buscas."],
    },
    "/perguntas": {
      tab: "Perguntas",
      what: "O analista: pergunte sobre as empresas cobertas e receba a resposta com a fonte de cada número.",
      how: [
        "Escolha a empresa num cartão ou diga o nome na pergunta, com o período (3T26, 2025).",
        "Use Perguntar para documentos e balanços; Agente para cotação, múltiplos, contas e comparações.",
        "Digite / no início do campo para os comandos prontos (/lucro, /pl, /agente…).",
        "Clique na marca ao lado de cada número (P1, M1, C1…) para ver de onde ele veio.",
      ],
    },
    "/forum": {
      tab: "Fórum",
      what: "Dúvidas e respostas entre quem usa a plataforma, sobre ela ou sobre as empresas.",
      how: [
        "Filtre os tópicos por empresa ou abra um para ler as respostas.",
        "Em + Novo tópico, escolha um apelido (sem cadastro), o título, a empresa e a dúvida.",
        "Respostas da equipe trazem o selo Equipe; texto impróprio pode ser denunciado.",
      ],
    },
    "/impacto": {
      tab: "Impacto",
      what: "Quanto a ação subiu ou caiu além do esperado em volta de cada fato relevante e divulgação de resultado.",
      how: [
        "Escolha a empresa; os eventos aparecem dos mais recentes para os mais antigos.",
        "Abra um evento para ver o gráfico da reação, o teste z e os documentos daquele dia (com link para o PDF).",
        "Significativo quer dizer que o movimento ficou fora do normal da ação; não prova causa.",
      ],
    },
    "/rede": {
      tab: "Rede",
      what: "Quem anda com quem na bolsa: as ações mais negociadas, o Ibovespa, o petróleo, o dólar e o minério no último ano.",
      how: [
        "Clique num ativo do grafo para ver com quem ele mais se correlaciona e o seu grupo.",
        "No Caminho de contágio, escolha a origem (Brent, dólar, minério…) e veja por onde um choque chega ao ativo.",
        "Na lista de eventos macro (Copom, choques, picos de notícias), clique num evento para pintar a árvore pela reação de cada ativo.",
      ],
    },
    "/operacao": {
      tab: "Operação",
      what: "Os bastidores: onde cada documento da CVM está no caminho até entrar nas buscas, e as últimas coletas.",
      how: [
        "Veja quantos documentos estão em cada etapa, por tipo, e o resultado das últimas coletas.",
        "As ações Coletar da CVM e Reprocessar falhas pedem o token de administrador.",
      ],
    },
  } as Record<string, { tab: string; what: string; how: string[] }>,
  hero: {
    eyebrow: "Analista B3 · pesquisa com fonte",
    titleBefore: "Pergunte sobre empresas da B3 e veja ",
    titleAccent: "de onde vem",
    titleAfter: " cada número.",
    lead: "Um analista que lê os documentos oficiais enviados à CVM e responde citando a fonte de cada dado: o balanço, a página do PDF, a cotação ou a conta feita.",
    start: "Começar a perguntar",
    data: "Ver os dados coletados",
  },
  sample: {
    label: "Exemplo de resposta",
    title: "Exemplo",
    sourced: "● com fontes",
    question: "Qual foi o lucro líquido da Petrobras no 3T26?",
    metric: "PETR4 · lucro líquido",
    value: "R$ 39,75 bi",
    before: "No 3T26, a Petrobras registrou lucro líquido de R$ 39,75 bilhões",
    after: ", segundo o ITR enviado à CVM.",
    caption: "F1 · ITR 3T26 · demonstração do resultado",
  },
  howToUse: "Como usar a plataforma?",
  howItWorks: "Como funciona",
  twoModes: "Dois modos de perguntar",
  covered: "Empresas cobertas",
  searchable: (n: string) => `${n} documentos pesquisáveis`,
  docs: (n: number) => `${n} docs`,
  goodToKnow: "Bom saber",
  limits: [
    "Usa o plano gratuito do modelo: há um limite diário de perguntas por pessoa.",
    "As cotações são de fim de dia, não em tempo real.",
    "O 4º trimestre aparece como “calculado”: ano (DFP) menos 9 meses (ITR).",
    "É ferramenta de pesquisa, não recomendação de investimento.",
  ],
};

const en: typeof pt = {
  pipeline: [
    {
      step: "Collection",
      body: "Every day the system downloads from CVM's open data the filings companies send (material facts, earnings releases, reports) and their quarterly and annual statements (ITR and DFP).",
    },
    {
      step: "Indexing",
      body: "Each PDF is read, split into passages and turned into vectors, so search finds the right passage by what the question means, not only by its words.",
    },
    {
      step: "Answer",
      body: "For each question, the most relevant passages and figures go to the language model, which answers citing every source. With no valid source, it says it found nothing.",
    },
  ],
  modes: [
    {
      name: "Ask",
      cost: "1 model call",
      body: "For what is in the filings and statements: profit, revenue, debt, material facts, guidance.",
      example: "What was Petrobras' net income in 3Q26?",
    },
    {
      name: "Agent",
      cost: "2 to 4 calls",
      body: "For what needs several sources or some math: quotes, P/E, dividend yield, margins, comparisons between companies.",
      example: "Is Petrobras' P/E above or below Vale's?",
    },
  ],
  guide: {
    "/": {
      tab: "Home",
      what: "This page: what the platform does, how it answers and which companies it covers.",
      how: ["Start here to see the covered companies and how many of each one's filings are searchable."],
    },
    "/perguntas": {
      tab: "Ask",
      what: "The analyst: ask about the covered companies and get an answer with the source of every number.",
      how: [
        "Pick the company on a card or name it in the question, with the period (3Q26, 2025).",
        "Use Ask for filings and statements; Agent for quotes, multiples, math and comparisons.",
        "Type / at the start of the field for ready commands (/profit, /pe, /agent…).",
        "Click the tag beside each number (P1, M1, C1…) to see where it came from.",
      ],
    },
    "/forum": {
      tab: "Forum",
      what: "Questions and answers between the people who use the platform, about it or about the companies.",
      how: [
        "Filter topics by company or open one to read the replies.",
        "Under + New topic, choose a nickname (no sign-up), the title, the company and the question.",
        "Replies from the team carry the Team badge; improper text can be reported.",
      ],
    },
    "/impacto": {
      tab: "Impact",
      what: "How much the stock rose or fell beyond what was expected around each material fact and earnings release.",
      how: [
        "Pick the company; events are listed from newest to oldest.",
        "Open an event for the reaction chart, the z-test and that day's filings (with a link to the PDF).",
        "Significant means the move was outside the stock's normal range; it does not prove cause.",
      ],
    },
    "/rede": {
      tab: "Network",
      what: "What moves with what on the exchange: the most traded stocks, the Ibovespa, oil, the dollar and iron ore over the last year.",
      how: [
        "Click an asset in the graph to see what it correlates with most and its cluster.",
        "Under Contagion path, pick the origin (Brent, dollar, iron ore…) and see how a shock reaches the asset.",
        "In the list of macro events (Copom, shocks, news spikes), click one to color the tree by each asset's reaction.",
      ],
    },
    "/operacao": {
      tab: "Operations",
      what: "Behind the scenes: where each CVM filing is on its way to being searchable, and the latest collections.",
      how: [
        "See how many filings are at each stage, by type, and the result of the latest collections.",
        "The Collect from CVM and Retry failures actions ask for the admin token.",
      ],
    },
  },
  hero: {
    eyebrow: "Analista B3 · sourced research",
    titleBefore: "Ask about Brazilian listed companies and see ",
    titleAccent: "where every number",
    titleAfter: " comes from.",
    lead: "An analyst that reads the official filings sent to CVM, Brazil's securities regulator, and answers citing the source of every figure: the statement, the PDF page, the quote or the math.",
    start: "Start asking",
    data: "See the collected data",
  },
  sample: {
    label: "Sample answer",
    title: "Sample",
    sourced: "● sourced",
    question: "What was Petrobras' net income in 3Q26?",
    metric: "PETR4 · net income",
    value: "R$39.75B",
    before: "In 3Q26, Petrobras reported net income of R$39.75 billion",
    after: ", according to the ITR filed with CVM.",
    caption: "F1 · ITR 3Q26 · income statement",
  },
  howToUse: "How to use the platform",
  howItWorks: "How it works",
  twoModes: "Two ways to ask",
  covered: "Covered companies",
  searchable: (n) => `${n} searchable filings`,
  docs: (n) => `${n} docs`,
  goodToKnow: "Good to know",
  limits: [
    "It runs on the model's free tier: each person has a daily question limit.",
    "Quotes are end of day, not real time.",
    "The 4th quarter shows as “calculated”: the year (DFP) minus 9 months (ITR).",
    "It is a research tool, not investment advice.",
  ],
};

export const home = { pt, en };
