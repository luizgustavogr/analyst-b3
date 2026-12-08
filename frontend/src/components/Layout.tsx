import { Link, NavLink, Outlet } from "react-router";
import { ThemeToggle } from "./ThemeToggle";
import { UsageBadge } from "./UsageBadge";

// Terminal tabs: the current page is lit in amber with a bar on top; the others
// light up on hover. The key hint (F1-F6) is decoration, hidden from readers.
const tab = ({ isActive }: { isActive: boolean }) =>
  `relative flex shrink-0 items-center whitespace-nowrap gap-2 px-1.5 py-3 font-mono text-[0.6875rem] tracking-[0.04em] sm:px-3 sm:text-xs sm:tracking-[0.08em] uppercase transition-colors duration-150 before:absolute before:inset-x-0 before:top-0 before:h-0.5 before:transition-colors before:duration-150 ${
    isActive
      ? "bg-panel text-accent before:bg-accent"
      : "text-muted hover:text-ink before:bg-transparent hover:before:bg-line-strong"
  }`;

// "end": Início is lit only on / itself; Fórum stays lit on /forum/123 too.
// "wide": only from sm up. Five tabs don't fit a phone; the logo already leads home.
const TABS = [
  { to: "/", label: "Início", end: true, wide: true },
  { to: "/perguntas", label: "Perguntas", end: true },
  { to: "/forum", label: "Fórum", end: false },
  { to: "/impacto", label: "Impacto", end: true },
  { to: "/rede", label: "Rede", end: true },
  { to: "/operacao", label: "Operação", end: true },
];

export function Layout() {
  return (
    <div className="flex min-h-screen flex-col">
      <a
        href="#conteudo"
        className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 focus:bg-panel focus:px-3 focus:py-2"
      >
        Pular para o conteúdo
      </a>
      <header className="sticky top-0 z-40 border-b border-line bg-bg/92 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-stretch justify-between gap-2 px-4 sm:gap-3 sm:px-5">
          <div className="flex min-w-0 items-stretch gap-2.5 sm:gap-6">
            <Link to="/" aria-label="Analista B3, início" className="flex shrink-0 items-center gap-2.5 font-mono text-sm font-semibold tracking-[0.04em] whitespace-nowrap text-ink">
              <span className="grid size-6 place-items-center bg-accent text-accent-ink" aria-hidden>
                <svg viewBox="0 0 20 20" className="size-4">
                  <path d="M2 15 7.5 9l3.5 3.5L18 5" fill="none" stroke="currentColor" strokeWidth={2.4} strokeLinecap="square" />
                </svg>
              </span>
              <span className="hidden sm:inline">
                ANALISTA<span className="text-accent">_</span>B3
              </span>
            </Link>
            <nav className="flex min-w-0 items-stretch overflow-x-auto border-x border-line [scrollbar-width:none]">
              {TABS.map((t, i) => (
                <NavLink
                  key={t.to}
                  to={t.to}
                  end={t.end}
                  className={(state) => `${tab(state)}${"wide" in t ? " max-sm:hidden" : ""}`}
                >
                  <span className="hidden text-faint xl:inline" aria-hidden>
                    F{i + 1}
                  </span>
                  {t.label}
                </NavLink>
              ))}
            </nav>
          </div>
          <div className="flex shrink-0 items-center gap-2 sm:gap-4">
            <UsageBadge />
            <ThemeToggle />
          </div>
        </div>
      </header>
      <main id="conteudo" className="mx-auto w-full max-w-6xl flex-1 px-5 py-10">
        <Outlet />
      </main>
      {/* Status bar, like the bottom line of a terminal. */}
      <footer className="border-t border-line bg-panel">
        <div className="label mx-auto flex max-w-6xl flex-wrap items-center gap-x-5 gap-y-1 px-5 py-2.5">
          <span className="flex items-center gap-2 text-pos">
            <span className="dot dot-live" aria-hidden />
            Fonte: dados abertos da CVM
          </span>
          <span>Respostas com citação da fonte</span>
          <span className="sm:ml-auto">Não é recomendação de investimento</span>
        </div>
      </footer>
    </div>
  );
}
