import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router";
import { api } from "../api/client";
import { COMPANIES } from "../lib/companies";
import { quarter } from "../lib/format";

const PIPELINE = [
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
];

const MODES = [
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
];

/** One card per tab of the header: what it is for and how to use it. */
const GUIDE = [
  {
    to: "/",
    tab: "Início",
    what: "Esta página: o que a plataforma faz, como ela responde e quais empresas cobre.",
    how: ["Comece aqui para ver as empresas cobertas e quantos documentos de cada uma já entram nas buscas."],
  },
  {
    to: "/perguntas",
    tab: "Perguntas",
    what: "O analista: pergunte em português sobre as empresas cobertas e receba a resposta com a fonte de cada número.",
    how: [
      "Escolha a empresa num cartão ou diga o nome na pergunta, com o período (3T26, 2025).",
      "Use Perguntar para documentos e balanços; Agente para cotação, múltiplos, contas e comparações.",
      "Digite / no início do campo para os comandos prontos (/lucro, /pl, /agente…).",
      "Clique na marca ao lado de cada número (P1, M1, C1…) para ver de onde ele veio.",
    ],
  },
  {
    to: "/forum",
    tab: "Fórum",
    what: "Dúvidas e respostas entre quem usa a plataforma, sobre ela ou sobre as empresas.",
    how: [
      "Filtre os tópicos por empresa ou abra um para ler as respostas.",
      "Em + Novo tópico, escolha um apelido (sem cadastro), o título, a empresa e a dúvida.",
      "Respostas da equipe trazem o selo Equipe; texto impróprio pode ser denunciado.",
    ],
  },
  {
    to: "/impacto",
    tab: "Impacto",
    what: "Quanto a ação subiu ou caiu além do esperado em volta de cada fato relevante e divulgação de resultado.",
    how: [
      "Escolha a empresa; os eventos aparecem dos mais recentes para os mais antigos.",
      "Abra um evento para ver o gráfico da reação, o teste z e os documentos daquele dia (com link para o PDF).",
      "Significativo quer dizer que o movimento ficou fora do normal da ação; não prova causa.",
    ],
  },
  {
    to: "/rede",
    tab: "Rede",
    what: "Quem anda com quem na bolsa: as ações mais negociadas, o Ibovespa, o petróleo, o dólar e o minério no último ano.",
    how: [
      "Clique num ativo do grafo para ver com quem ele mais se correlaciona e o seu grupo.",
      "No Caminho de contágio, escolha a origem (Brent, dólar, minério…) e veja por onde um choque chega ao ativo.",
      "Na lista de eventos macro (Copom, choques, picos de notícias), clique num evento para pintar a árvore pela reação de cada ativo.",
    ],
  },
  {
    to: "/operacao",
    tab: "Operação",
    what: "Os bastidores: onde cada documento da CVM está no caminho até entrar nas buscas, e as últimas coletas.",
    how: [
      "Veja quantos documentos estão em cada etapa, por tipo, e o resultado das últimas coletas.",
      "As ações Coletar da CVM e Reprocessar falhas pedem o token de administrador.",
    ],
  },
];

/** The front door: what the platform is, how it answers and where to start. */
export function HomePage() {
  // Same query (and cache) as the board on the Perguntas page.
  const companies = useQuery({ queryKey: ["companies"], queryFn: api.companies, staleTime: Infinity });
  const total = companies.data?.reduce((sum, c) => sum + c.documents, 0);

  return (
    <div className="space-y-16">
      {/* Hero: the promise on the left, a sample of the terminal on the right. */}
      <section className="grid items-center gap-10 lg:grid-cols-[1.1fr_1fr]">
        <div>
          <p className="label flex items-center gap-2">
            <span className="text-accent">●</span> Analista B3 · pesquisa com fonte
          </p>
          <h1 className="mt-3 text-3xl leading-[1.1] font-semibold tracking-tight text-ink sm:text-[2.75rem]">
            Pergunte sobre empresas da B3 e veja <span className="text-accent">de onde vem</span> cada número.
          </h1>
          <p className="mt-4 max-w-xl text-base leading-relaxed text-muted">
            Um analista que lê os documentos oficiais enviados à CVM e responde em português, citando a fonte de
            cada dado: o balanço, a página do PDF, a cotação ou a conta feita.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link to="/perguntas" className="btn btn-primary">
              Começar a perguntar
              <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth={2.2} aria-hidden>
                <path d="M5 12h14M13 6l6 6-6 6" strokeLinecap="square" />
              </svg>
            </Link>
            <Link to="/operacao" className="btn btn-secondary">
              Ver os dados coletados
            </Link>
          </div>
        </div>

        <figure className="card overflow-hidden border-t-2 border-t-accent" aria-label="Exemplo de resposta">
          <div className="card-head">
            <span className="label text-ink">Exemplo</span>
            <span className="label text-pos">● com fontes</span>
          </div>
          <div className="space-y-4 p-5">
            <p className="num text-sm text-muted">
              <span className="text-accent">&gt;</span> Qual foi o lucro líquido da Petrobras no 3T26?
            </p>
            <div>
              <div className="label">PETR4 · lucro líquido</div>
              <div className="num mt-1 text-[2.25rem] leading-none font-semibold tracking-tight text-accent">
                R$ 39,75 bi
              </div>
            </div>
            <p className="text-sm leading-relaxed text-ink">
              No 3T26, a Petrobras registrou lucro líquido de R$ 39,75 bilhões{" "}
              <span className="num bg-accent-soft px-1 text-[0.72rem] font-medium text-accent">F1</span>, segundo
              o ITR enviado à CVM.
            </p>
            <figcaption className="label border-t border-line pt-3">
              F1 · ITR 3T26 · demonstração do resultado
            </figcaption>
          </div>
        </figure>
      </section>

      {/* A tour of the tabs. */}
      <section aria-labelledby="como-usar-plataforma">
        <h2
          id="como-usar-plataforma"
          className="label mb-4 flex items-center gap-3 text-ink after:h-px after:flex-1 after:bg-line"
        >
          Como usar a plataforma?
        </h2>
        <ul className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
          {GUIDE.map((g) => (
            <li key={g.to} className="card flex flex-col p-5">
              <h3>
                <Link
                  to={g.to}
                  className="font-mono text-sm font-semibold tracking-[0.06em] text-accent uppercase hover:underline"
                >
                  {g.tab}
                </Link>
              </h3>
              <p className="mt-2 text-sm leading-relaxed text-ink">{g.what}</p>
              <ul className="mt-3 space-y-1.5 border-t border-line pt-3 text-sm leading-relaxed text-muted">
                {g.how.map((step) => (
                  <li key={step} className="flex gap-2">
                    <span className="text-accent" aria-hidden>
                      ›
                    </span>
                    <span>{step}</span>
                  </li>
                ))}
              </ul>
            </li>
          ))}
        </ul>
      </section>

      {/* How an answer is made. */}
      <section>
        <h2 className="label mb-4 flex items-center gap-3 text-ink after:h-px after:flex-1 after:bg-line">
          Como funciona
        </h2>
        <ol className="grid gap-px border border-line bg-line md:grid-cols-3">
          {PIPELINE.map((p, i) => (
            <li key={p.step} className="bg-panel p-5">
              <span className="num text-xs font-semibold text-accent">{String(i + 1).padStart(2, "0")}</span>
              <h3 className="mt-1 text-base font-semibold text-ink">{p.step}</h3>
              <p className="mt-2 text-sm leading-relaxed text-muted">{p.body}</p>
            </li>
          ))}
        </ol>
      </section>

      {/* The two ways to ask. */}
      <section>
        <h2 className="label mb-4 flex items-center gap-3 text-ink after:h-px after:flex-1 after:bg-line">
          Dois modos de perguntar
        </h2>
        <div className="grid gap-3 md:grid-cols-2">
          {MODES.map((m) => (
            <div key={m.name} className="card p-5">
              <div className="flex items-baseline justify-between gap-3">
                <h3 className="font-mono text-sm font-semibold tracking-[0.06em] text-accent uppercase">{m.name}</h3>
                <span className="label">{m.cost}</span>
              </div>
              <p className="mt-2 text-sm leading-relaxed text-muted">{m.body}</p>
              <p className="num mt-4 border-t border-line pt-3 text-xs text-faint">
                <span className="text-accent">&gt;</span> {m.example}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* What is covered, with live numbers. */}
      <section>
        <h2 className="label mb-4 flex items-center gap-3 text-ink after:h-px after:flex-1 after:bg-line">
          Empresas cobertas
          {total !== undefined && <span className="text-faint">· {total.toLocaleString("pt-BR")} documentos pesquisáveis</span>}
        </h2>
        <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5">
          {COMPANIES.map((c) => {
            const stats = companies.data?.find((s) => s.tickers.includes(c.ticker));
            return (
              <li key={c.ticker} className="tile px-4 py-3">
                <div className="num text-lg font-semibold text-ink">{c.ticker}</div>
                <div className="text-sm text-muted">{c.name}</div>
                <div className="label mt-2">
                  {stats ? `${stats.documents} docs` : "–"}
                  {stats?.latest_period ? ` · ${quarter(stats.latest_period)}` : ""}
                </div>
              </li>
            );
          })}
        </ul>
      </section>

      {/* Honest limits. */}
      <section className="card grid gap-6 p-6 md:grid-cols-[auto_1fr] md:items-center">
        <h2 className="label text-ink">Bom saber</h2>
        <ul className="grid gap-x-8 gap-y-2 text-sm text-muted sm:grid-cols-2">
          <li>
            <span className="text-accent">›</span> Usa o plano gratuito do modelo: há um limite diário de perguntas
            por pessoa.
          </li>
          <li>
            <span className="text-accent">›</span> As cotações são de fim de dia, não em tempo real.
          </li>
          <li>
            <span className="text-accent">›</span> O 4º trimestre aparece como “calculado”: ano (DFP) menos 9 meses
            (ITR).
          </li>
          <li>
            <span className="text-accent">›</span> É ferramenta de pesquisa, não recomendação de investimento.
          </li>
        </ul>
      </section>
    </div>
  );
}
