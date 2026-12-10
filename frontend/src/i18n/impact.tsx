import type { ReactNode } from "react";

type MethodArgs = {
  estimation: number;
  gap: number;
  benchmark: string;
  window: [number, number];
  z: number;
  payouts: boolean;
};

const B = ({ children }: { children: string }) => <b className="text-ink">{children}</b>;

const pt = {
  significant: "significativo",
  normal: "dentro do normal",
  noHistory: "sem histórico",
  filedOn: "entregue à CVM em",
  car: "Retorno anormal acumulado: quanto a ação andou além do que o mercado explicaria, somado na janela",
  zTest: "Teste z",
  zHint: (z: number) => `|z| ≥ ${z} é significativo`,
  beta: (benchmark: string) => `Beta vs ${benchmark}`,
  dayZero: "Dia 0",
  dayZeroHint: "1º pregão a partir da entrega à CVM",
  warning: "Atenção:",
  notEnough: "Não há pregões suficientes antes deste evento para estimar o comportamento normal da ação.",
  method: "Como calculamos",
  methodTag: "estudo de evento · modelo de mercado",
  methodBody: (m: MethodArgs): ReactNode[] => [
    <>
      Para cada fato relevante ou divulgação de resultado, o <B>dia 0</B> é o primeiro pregão a partir da entrega à
      CVM. Em {m.estimation} pregões anteriores (parando {m.gap} antes do evento) estimamos como a ação costuma andar
      junto com o {m.benchmark}, ETF do Ibovespa: o <B>modelo de mercado</B>.
    </>,
    <>
      O <B>retorno anormal</B> de cada dia é o retorno da ação, com dividendos e JCP somados, menos o esperado pelo
      modelo. O <B>CAR</B> soma os pregões [{m.window[0]}, +{m.window[1]}]: a véspera pega vazamentos e o dia seguinte
      pega documentos entregues depois do fechamento. Com |z| ≥ {m.z} a reação é maior do que a ação costuma variar
      sozinha (cerca de 5% de chance de ser acaso).
    </>,
    <>
      É associação estatística, não prova de causa: outra notícia no mesmo dia também mexe no preço. Preços oficiais
      do COTAHIST da B3{m.payouts ? "; proventos do dados-b3" : ""}.
    </>,
  ],
  eyebrow: "Reação do preço · estudo de evento",
  title: "Impacto dos fatos relevantes",
  lead: "Quanto a ação subiu ou caiu além do que o mercado explicaria, em volta de cada fato relevante e divulgação de resultado enviados à CVM.",
  company: "Empresa",
  measured: "Eventos medidos",
  significantCount: "Significativos",
  pricesThrough: "Preços até",
  payouts: "Proventos",
  adjusted: "descontados",
  notAdjusted: "não descontados",
  none: "Nenhum fato relevante ou resultado com data de entrega ainda.",
  noneHint: "Eles aparecem depois da próxima coleta da CVM.",
  events: "Eventos",
  newestFirst: "mais recentes primeiro",
  chart: {
    label: (first: number, last: number) => `Retorno anormal diário de ${first} a +${last} pregões em torno do dia 0`,
    session: "pregão",
    sessionHead: "Pregão",
    point: (offset: number, date: string, value: string) => `Pregão ${offset}, ${date}: ${value}`,
    above: "acima do esperado",
    below: "abaixo do esperado",
    table: "Ver em tabela",
    date: "Data",
    abnormal: "Retorno anormal",
  },
};

const en: typeof pt = {
  significant: "significant",
  normal: "within normal",
  noHistory: "no history",
  filedOn: "filed with CVM on",
  car: "Cumulative abnormal return: how far the stock moved beyond what the market explains, summed over the window",
  zTest: "z-test",
  zHint: (z) => `|z| ≥ ${z} is significant`,
  beta: (benchmark) => `Beta vs ${benchmark}`,
  dayZero: "Day 0",
  dayZeroHint: "1st session from the filing with CVM",
  warning: "Warning:",
  notEnough: "There are not enough sessions before this event to estimate the stock's normal behavior.",
  method: "How we calculate",
  methodTag: "event study · market model",
  methodBody: (m) => [
    <>
      For each material fact or earnings release, <B>day 0</B> is the first session from the filing with CVM. Over{" "}
      {m.estimation} earlier sessions (stopping {m.gap} before the event) we estimate how the stock usually moves with{" "}
      {m.benchmark}, the Ibovespa ETF: the <B>market model</B>.
    </>,
    <>
      Each day's <B>abnormal return</B> is the stock's return, with dividends and interest on equity added back, minus
      what the model expects. The <B>CAR</B> sums sessions [{m.window[0]}, +{m.window[1]}]: the day before catches
      leaks and the day after catches filings sent after the close. With |z| ≥ {m.z} the reaction is larger than the
      stock usually moves on its own (about a 5% chance of being luck).
    </>,
    <>
      It is a statistical association, not proof of cause: other news on the same day also moves the price. Official
      prices from B3's COTAHIST{m.payouts ? "; payouts from dados-b3" : ""}.
    </>,
  ],
  eyebrow: "Price reaction · event study",
  title: "Impact of material facts",
  lead: "How much the stock rose or fell beyond what the market explains, around each material fact and earnings release filed with CVM.",
  company: "Company",
  measured: "Events measured",
  significantCount: "Significant",
  pricesThrough: "Prices through",
  payouts: "Payouts",
  adjusted: "adjusted",
  notAdjusted: "not adjusted",
  none: "No material fact or earnings release with a filing date yet.",
  noneHint: "They show up after the next CVM collection.",
  events: "Events",
  newestFirst: "newest first",
  chart: {
    label: (first, last) => `Daily abnormal return from ${first} to +${last} sessions around day 0`,
    session: "session",
    sessionHead: "Session",
    point: (offset, date, value) => `Session ${offset}, ${date}: ${value}`,
    above: "above expected",
    below: "below expected",
    table: "See as a table",
    date: "Date",
    abnormal: "Abnormal return",
  },
};

export const impact = { pt, en };
