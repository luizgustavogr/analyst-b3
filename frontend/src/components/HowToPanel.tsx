import { useState } from "react";

const KEY = "analista-b3-guide";

/**
 * After the first visit, whatever the user left it as. On the first visit, open on
 * wider screens; on a phone it would fill the whole first screen, so it starts closed.
 */
function readOpen(): boolean {
  try {
    const saved = localStorage.getItem(KEY);
    if (saved) return saved === "open";
  } catch {
    // Private mode: fall through to the default.
  }
  return typeof window.matchMedia !== "function" || window.matchMedia("(min-width: 640px)").matches;
}

const STEPS = [
  {
    title: "Escolha a empresa",
    body: (
      <>
        Os cartões mostram as cinco empresas cobertas, quantos documentos de cada uma já entram nas buscas e o
        último trimestre com balanço. Clicar num cartão troca as sugestões por perguntas sobre ela.
      </>
    ),
  },
  {
    title: "Escolha o modo",
    body: (
      <>
        <b className="font-medium text-ink">Perguntar</b> busca nos documentos e nos números enviados à CVM, com
        uma chamada ao modelo. <b className="font-medium text-ink">Agente</b> também consulta cotações, calcula
        múltiplos (P/L, dividend yield) e compara empresas; mostra cada passo e usa de 2 a 4 chamadas.
      </>
    ),
  },
  {
    title: "Pergunte com período",
    body: (
      <>
        Diga a empresa e o período: <span className="num text-ink">3T26</span>,{" "}
        <span className="num text-ink">2025</span>. <Kbd>/</Kbd> no início do campo abre os comandos
        (<span className="num text-ink">/lucro</span>, <span className="num text-ink">/pl</span>,{" "}
        <span className="num text-ink">/agente</span>…); <Kbd>↵</Kbd> envia.
      </>
    ),
  },
  {
    title: "Confira a fonte",
    body: (
      <>
        Cada número vem com uma marca: <Tag>F1</Tag> número das demonstrações, <Tag>P1</Tag> trecho de documento
        (abre o PDF na página), <Tag>M1</Tag> cotação, <Tag>I1</Tag> reação do preço, <Tag>R1</Tag> rede do mercado,
        <Tag>E1</Tag> evento macro,
        <Tag>C1</Tag> cálculo. Clique na marca para ver a fonte.
      </>
    ),
  },
];

function Kbd({ children }: { children: string }) {
  return <kbd className="num border border-line-strong px-1 text-[0.75rem] text-ink">{children}</kbd>;
}

function Tag({ children }: { children: string }) {
  return <span className="num bg-accent-soft px-1 text-[0.75rem] font-medium text-accent">{children}</span>;
}

/** How to use the page, beside the work: collapsible, and the choice is remembered. */
export function HowToPanel() {
  const [open, setOpen] = useState(readOpen);
  const toggle = () => {
    const next = !open;
    setOpen(next);
    try {
      localStorage.setItem(KEY, next ? "open" : "closed");
    } catch {
      // Private mode: the panel just won't remember.
    }
  };

  return (
    <section className="card" aria-labelledby="como-usar">
      <button
        type="button"
        onClick={toggle}
        aria-expanded={open}
        aria-controls="como-usar-corpo"
        className={`card-head w-full text-left transition-colors duration-150 hover:bg-line/40 ${open ? "" : "border-b-0"}`}
      >
        <span id="como-usar" className="label flex items-center gap-2 text-ink">
          <span className="text-accent">?</span> Como usar
        </span>
        <span className="label flex items-center gap-1.5">
          {open ? "Ocultar" : "Mostrar"}
          <svg
            viewBox="0 0 24 24"
            className={`size-3.5 transition-transform duration-150 ${open ? "rotate-180" : ""}`}
            fill="none"
            stroke="currentColor"
            strokeWidth={2}
            aria-hidden
          >
            <path d="m6 9 6 6 6-6" strokeLinecap="square" />
          </svg>
        </span>
      </button>
      {open && (
        <div id="como-usar-corpo">
          <ol className="grid gap-px bg-line sm:grid-cols-2 lg:grid-cols-4">
            {STEPS.map((step, i) => (
              <li key={step.title} className="bg-panel p-4">
                <div className="flex items-baseline gap-2">
                  <span className="num text-xs font-semibold text-accent">{String(i + 1).padStart(2, "0")}</span>
                  <h2 className="text-sm font-semibold text-ink">{step.title}</h2>
                </div>
                <p className="mt-1.5 text-[0.8125rem] leading-relaxed text-muted">{step.body}</p>
              </li>
            ))}
          </ol>
          <p className="label border-t border-line px-4 py-2.5 normal-case tracking-normal">
            Cada pessoa tem um limite diário de perguntas, e o contador no topo mostra a cota do modelo para hoje.
            As cotações são de fim de dia. As respostas não são recomendação de investimento.
          </p>
        </div>
      )}
    </section>
  );
}
