const pt = {
  tabs: {
    home: "Início",
    ask: "Perguntas",
    forum: "Fórum",
    impact: "Impacto",
    network: "Rede",
    ops: "Operação",
  },
  skip: "Pular para o conteúdo",
  logo: "Analista B3, início",
  footer: {
    source: "Fonte: dados abertos da CVM",
    cited: "Respostas com citação da fonte",
    advice: "Não é recomendação de investimento",
  },
  theme: {
    system: "Tema do sistema",
    light: "Tema claro",
    dark: "Tema escuro",
    switchTo: (now: string, next: string) => `${now}. Trocar para ${next.toLowerCase()}`,
  },
  usage: {
    title: (resets: string) => `Chamadas ao Gemini restantes hoje (plano gratuito). Renova em ${resets}.`,
    short: "Gemini hoje",
    meter: "Chamadas ao Gemini restantes hoje",
    checking: "consultando a cota",
    resets: (resets: string) => `Renova em ${resets}`,
  },
};

const en: typeof pt = {
  tabs: {
    home: "Home",
    ask: "Ask",
    forum: "Forum",
    impact: "Impact",
    network: "Network",
    ops: "Operations",
  },
  skip: "Skip to content",
  logo: "Analista B3, home",
  footer: {
    source: "Source: CVM open data",
    cited: "Every answer cites its source",
    advice: "Not investment advice",
  },
  theme: {
    system: "System theme",
    light: "Light theme",
    dark: "Dark theme",
    switchTo: (now, next) => `${now}. Switch to ${next.toLowerCase()}`,
  },
  usage: {
    title: (resets) => `Gemini calls left today (free tier). Resets at ${resets}.`,
    short: "Gemini today",
    meter: "Gemini calls left today",
    checking: "checking the quota",
    resets: (resets) => `Resets at ${resets}`,
  },
};

export const layout = { pt, en };
