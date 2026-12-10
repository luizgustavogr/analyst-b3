import type { ReactNode } from "react";

type NetMethod = {
  topShares: number;
  minPresence: number;
  windowSessions: number;
  minOverlap: number;
  maxDailyMove: number;
};

type EventMethod = {
  shockSigmas: number;
  shockLookback: number;
  newsSigmas: number;
  newsLookback: number;
  estimationSessions: number;
  window: [number, number];
  z: number;
};

const B = ({ children }: { children: string }) => <b className="text-ink">{children}</b>;

const pt = {
  references: {
    BOVA11: "o Ibovespa",
    BRENT: "o Brent",
    USDBRL: "o dólar",
    IRONORE: "o minério de ferro",
  } as Record<string, string>,
  noGroup: "Sem grupo",
  group: (id: number) => `Grupo ${id}`,
  asset: {
    movesMost: "anda mais com",
    thanWith: "do que com",
    rhoHint: "Correlação dos retornos diários (ρ): +1 andam juntos, 0 sem relação, −1 em sentidos opostos.",
    peers: "Ações que mais andam junto",
    treeLinks: "Ligações na árvore",
    linksHint: "Quantos ativos se ligam direto a este na árvore",
    links: "Ligações",
    centralityHint: "Em quantos caminhos entre outros dois ativos este fica no meio (betweenness)",
    centrality: "Centralidade",
    rank: (n: number) => `${n}º`,
    of: "de",
    sameGroup: "No mesmo grupo",
  },
  legend: {
    share: "ação",
    index: "Ibovespa",
    macro: "Brent, dólar e minério",
    covered: "empresa coberta pelo assistente",
    size: "maior = mais central · linha grossa = correlação forte",
    table: "Ver ligações em tabela",
    asset: "Ativo",
    linkedTo: "Ligado a",
  },
  groups: {
    title: "Grupos que andam juntos",
    hint: "clique para destacar",
    assets: (n: number) => `${n} ativos`,
    colored: (n: number) => `Só os ${n} maiores grupos têm cor; os demais aparecem em cinza no grafo.`,
  },
  method: {
    title: "Como calculamos",
    tag: "árvore geradora mínima · Louvain",
    body: (m: NetMethod, modularity: string, weak: boolean): ReactNode[] => [
      <>
        Entram as {m.topShares} ações mais negociadas na janela (uma classe por empresa, presentes em ao menos{" "}
        {m.minPresence}% dos pregões), sempre com as empresas cobertas pelo assistente, mais o BOVA11 no lugar do
        Ibovespa, o petróleo Brent, o dólar e o minério de ferro. Para cada par calculamos a correlação dos retornos
        diários nos últimos {m.windowSessions} pregões, com ao menos {m.minOverlap} dias em comum. Variações acima de{" "}
        {m.maxDailyMove}% num dia (grupamentos, desdobramentos) são descartadas.
      </>,
      <>
        A correlação vira uma distância (√(2(1 − ρ)), de Mantegna) e a <B>árvore geradora mínima</B> liga todos os
        ativos usando só os pares mais próximos, sem ciclos: cada ativo fica pendurado em quem mais anda com ele. Os{" "}
        <B>grupos</B> saem do algoritmo de Louvain sobre as correlações positivas; a <B>centralidade</B> conta em
        quantos caminhos da árvore o ativo fica no meio.
      </>,
      <>
        A modularidade Q mede quão separados os grupos estão (0 a 1).{" "}
        {weak
          ? `Aqui ela é baixa (${modularity}): no período quase tudo andou junto com o mercado, então leia os grupos como tendências, não como blocos isolados.`
          : "Acima de 0,3 os grupos já são bem distintos."}
      </>,
      <>
        Limitações: o BOVA11 contém as próprias ações, o que puxa as correlações com ele para cima; o dólar é a PTAX
        do Banco Central, fixada por volta das 13h, e não o fechamento; o minério é o contrato principal da bolsa de
        Dalian, em yuan, que fecha antes da abertura da B3, some nos feriados chineses e pode dar um degrau quando o
        vencimento principal muda. Correlação é associação, não causa, e muda com o tempo. Não é recomendação de
        investimento.
      </>,
      <>
        O <B>caminho de contágio</B> é o trajeto pela árvore (Dijkstra com a distância de Mantegna; numa árvore ele é
        único). No grafo completo o caminho mais curto seria sempre a ligação direta, então é a árvore que mostra a
        cadeia dos pares mais próximos.
      </>,
    ],
    events: (e: EventMethod): ReactNode => (
      <>
        <B>Eventos macro</B>, atualizados todo dia: reuniões do Copom (API do Banco Central; o comunicado sai depois
        do fechamento, então o dia 0 é o pregão seguinte), choques do Brent, do dólar e do minério (≥ {e.shockSigmas}{" "}
        desvios dos {e.shockLookback} retornos anteriores) e picos de notícias sobre o Brasil no GDELT (≥{" "}
        {e.newsSigmas} desvios acima dos {e.newsLookback} dias anteriores). Choques e picos em dias seguidos contam
        como um só. A reação de cada ativo é o retorno além da sua própria média (modelo de média constante,{" "}
        {e.estimationSessions} pregões), somado em [{e.window[0]}, +{e.window[1]}]; |z| ≥ {e.z} é significativo. Sem
        descontar o mercado: um choque que derruba a bolsa toda aparece em todas as ações. O GDELT codifica notícias
        de forma automática e erra às vezes (ex.: uma cidade chamada Brazil nos EUA); por isso só contam picos de
        volume, nunca uma notícia isolada.
      </>
    ),
    sources:
      "Fontes: COTAHIST da B3, Brent da EIA (via FRED), PTAX e Copom do Banco Central, minério da bolsa de Dalian (via Sina Finance) e eventos do GDELT Project.",
  },
  path: {
    title: "Caminho de contágio",
    to: (asset: string) => `até ${asset}`,
    origin: "Origem do choque",
    from: "De",
    other: "Outra origem",
    otherAsset: "outro ativo…",
    pick: (asset: string) =>
      `Escolha de onde parte o choque para ver por quais ativos ele passaria até ${asset}, pelos pares que mais andam juntos.`,
    notLinked: (a: string, b: string) => `${a} e ${b} não estão ligados na árvore.`,
    path: "Caminho",
    weakestHint: "A ligação de menor correlação no caminho: por ela passa menos do choque",
    weakest: "Elo mais fraco",
    directHint: "Correlação entre as duas pontas, sem passar pela árvore",
    direct: "Correlação direta",
    note: "O caminho liga os pares que mais andam juntos: mostra por onde um choque tende a se espalhar, não prova que se espalhe. Quanto mais fraco o elo, menos passa.",
  },
  events: {
    title: "Eventos macro do último ano",
    hint: "clique para pintar a rede",
    kind: "Tipo de evento",
    all: "Todos",
    none: "Nenhum evento desse tipo no período.",
    right: "À direita: ações com reação significativa / medidas, e a reação do Ibovespa.",
    noNews: " As notícias do GDELT ainda não foram carregadas.",
  },
  event: {
    close: "fechar evento",
    window: (first: number, last: number) =>
      `Reação somada nos pregões [${first}, +${last}] em torno do dia 0, o 1º pregão a partir de`,
    copom: " (o comunicado sai depois do fechamento)",
    significant: "significativo",
    normal: "dentro do normal",
    noHistory: "sem histórico",
    reacted: "Ações que reagiram",
    of: "de",
    warning: "Atenção:",
    overlap: (list: string) => `outro evento na mesma janela (${list}); a reação mistura os dois.`,
    moved: "Reações significativas",
  },
  reaction: {
    up: "subiu além do normal",
    down: "caiu além do normal",
    normal: "dentro do normal",
    noHistory: "sem histórico",
  },
  page: {
    eyebrow: "Correlação · árvore geradora mínima",
    title: "Rede do mercado",
    lead: "Quem anda com quem na bolsa: as ações mais negociadas, o Ibovespa, o petróleo, o dólar e o minério, ligados pelos pares que mais se movem juntos no último ano.",
    assets: "Ativos",
    window: "Janela",
    sessions: (n: number) => `${n} pregões`,
    hub: "Centro da árvore",
    hubLinks: (n: number) => `${n} ligações diretas`,
    modularity: "Modularidade Q",
    modularityHint: "Quão separados estão os grupos, de 0 a 1",
    tree: "Árvore de correlações",
    clickAsset: "clique num ativo",
  },
  graph: {
    label: (n: number) => `Árvore geradora mínima de ${n} ativos`,
    reaction: "reação",
    noHistory: "sem histórico para medir",
    rhoWith: "ρ com",
    treeLinks: "ligações na árvore",
  },
};

const en: typeof pt = {
  references: {
    BOVA11: "the Ibovespa",
    BRENT: "Brent",
    USDBRL: "the dollar",
    IRONORE: "iron ore",
  },
  noGroup: "No cluster",
  group: (id) => `Cluster ${id}`,
  asset: {
    movesMost: "moves most with",
    thanWith: "than with",
    rhoHint: "Correlation of daily returns (ρ): +1 move together, 0 unrelated, −1 opposite directions.",
    peers: "Stocks that move most alike",
    treeLinks: "Links in the tree",
    linksHint: "How many assets link directly to this one in the tree",
    links: "Links",
    centralityHint: "How many paths between two other assets go through this one (betweenness)",
    centrality: "Centrality",
    rank: (n) => {
      const suffix = n % 10 === 1 && n % 100 !== 11 ? "st" : n % 10 === 2 && n % 100 !== 12 ? "nd" : n % 10 === 3 && n % 100 !== 13 ? "rd" : "th";
      return `${n}${suffix}`;
    },
    of: "of",
    sameGroup: "In the same cluster",
  },
  legend: {
    share: "stock",
    index: "Ibovespa",
    macro: "Brent, dollar and iron ore",
    covered: "company covered by the assistant",
    size: "larger = more central · thicker line = stronger correlation",
    table: "See links as a table",
    asset: "Asset",
    linkedTo: "Linked to",
  },
  groups: {
    title: "Clusters that move together",
    hint: "click to highlight",
    assets: (n) => `${n} assets`,
    colored: (n) => `Only the ${n} largest clusters have a color; the rest show in gray in the graph.`,
  },
  method: {
    title: "How we calculate",
    tag: "minimum spanning tree · Louvain",
    body: (m, modularity, weak) => [
      <>
        It takes the {m.topShares} most traded stocks in the window (one share class per company, present in at least{" "}
        {m.minPresence}% of sessions), always including the companies the assistant covers, plus BOVA11 standing in
        for the Ibovespa, Brent crude, the dollar and iron ore. For each pair we compute the correlation of daily
        returns over the last {m.windowSessions} sessions, with at least {m.minOverlap} days in common. Moves above{" "}
        {m.maxDailyMove}% in a day (reverse splits, splits) are dropped.
      </>,
      <>
        The correlation becomes a distance (√(2(1 − ρ)), after Mantegna) and the <B>minimum spanning tree</B> links
        every asset using only the closest pairs, with no cycles: each asset hangs from the one it moves most with.
        The <B>clusters</B> come from the Louvain algorithm over the positive correlations; <B>centrality</B> counts
        how many tree paths go through the asset.
      </>,
      <>
        Modularity Q measures how separate the clusters are (0 to 1).{" "}
        {weak
          ? `Here it is low (${modularity}): over the period almost everything moved with the market, so read the clusters as tendencies, not isolated blocks.`
          : "Above 0.3 the clusters are already quite distinct."}
      </>,
      <>
        Limitations: BOVA11 holds the stocks themselves, which pushes their correlations with it up; the dollar is the
        Central Bank's PTAX rate, set around 1 p.m., not the close; iron ore is the front contract on the Dalian
        exchange, in yuan, which closes before B3 opens, is missing on Chinese holidays and can jump when the front
        month rolls. Correlation is association, not cause, and it changes over time. This is not investment advice.
      </>,
      <>
        The <B>contagion path</B> is the route along the tree (Dijkstra with Mantegna's distance; in a tree it is
        unique). In the full graph the shortest path would always be the direct link, so it is the tree that shows the
        chain of closest pairs.
      </>,
    ],
    events: (e) => (
      <>
        <B>Macro events</B>, updated daily: Copom meetings (Central Bank API; the statement comes out after the close,
        so day 0 is the next session), shocks in Brent, the dollar and iron ore (≥ {e.shockSigmas} standard deviations
        of the {e.shockLookback} previous returns) and spikes in news about Brazil on GDELT (≥ {e.newsSigmas} standard
        deviations above the {e.newsLookback} previous days). Shocks and spikes on consecutive days count as one. Each
        asset's reaction is its return beyond its own average (constant-mean model, {e.estimationSessions} sessions),
        summed over [{e.window[0]}, +{e.window[1]}]; |z| ≥ {e.z} is significant. The market is not netted out: a shock
        that sinks the whole exchange shows in every stock. GDELT codes news automatically and sometimes gets it wrong
        (e.g. a town called Brazil in the US); that is why only volume spikes count, never a single story.
      </>
    ),
    sources:
      "Sources: B3's COTAHIST, Brent from the EIA (via FRED), PTAX and Copom from the Central Bank of Brazil, iron ore from the Dalian exchange (via Sina Finance) and events from the GDELT Project.",
  },
  path: {
    title: "Contagion path",
    to: (asset) => `to ${asset}`,
    origin: "Shock origin",
    from: "From",
    other: "Other origin",
    otherAsset: "other asset…",
    pick: (asset) =>
      `Pick where the shock starts to see which assets it would pass through to reach ${asset}, along the pairs that move most alike.`,
    notLinked: (a, b) => `${a} and ${b} are not linked in the tree.`,
    path: "Path",
    weakestHint: "The link with the lowest correlation on the path: the least of the shock gets through it",
    weakest: "Weakest link",
    directHint: "Correlation between the two ends, without going through the tree",
    direct: "Direct correlation",
    note: "The path links the pairs that move most alike: it shows where a shock tends to spread, not that it will. The weaker the link, the less gets through.",
  },
  events: {
    title: "Macro events of the last year",
    hint: "click to color the network",
    kind: "Event type",
    all: "All",
    none: "No events of this type in the period.",
    right: "On the right: stocks with a significant reaction / measured, and the Ibovespa's reaction.",
    noNews: " GDELT news has not been loaded yet.",
  },
  event: {
    close: "close event",
    window: (first, last) => `Reaction summed over sessions [${first}, +${last}] around day 0, the 1st session from`,
    copom: " (the statement comes out after the close)",
    significant: "significant",
    normal: "within normal",
    noHistory: "no history",
    reacted: "Stocks that reacted",
    of: "of",
    warning: "Warning:",
    overlap: (list) => `another event in the same window (${list}); the reaction mixes both.`,
    moved: "Significant reactions",
  },
  reaction: {
    up: "rose beyond normal",
    down: "fell beyond normal",
    normal: "within normal",
    noHistory: "no history",
  },
  page: {
    eyebrow: "Correlation · minimum spanning tree",
    title: "Market network",
    lead: "What moves with what on the exchange: the most traded stocks, the Ibovespa, oil, the dollar and iron ore, linked by the pairs that moved most alike over the last year.",
    assets: "Assets",
    window: "Window",
    sessions: (n) => `${n} sessions`,
    hub: "Tree hub",
    hubLinks: (n) => `${n} direct links`,
    modularity: "Modularity Q",
    modularityHint: "How separate the clusters are, from 0 to 1",
    tree: "Correlation tree",
    clickAsset: "click an asset",
  },
  graph: {
    label: (n) => `Minimum spanning tree of ${n} assets`,
    reaction: "reaction",
    noHistory: "no history to measure",
    rhoWith: "ρ with",
    treeLinks: "links in the tree",
  },
};

export const network = { pt, en };
