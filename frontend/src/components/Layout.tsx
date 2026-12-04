import { NavLink, Outlet } from "react-router";
import { ThemeToggle } from "./ThemeToggle";
import { UsageBadge } from "./UsageBadge";

// The current page carries a 2px bar under its word; the others draw it on hover.
const link = ({ isActive }: { isActive: boolean }) =>
  `relative py-4 text-sm transition-colors duration-150 after:absolute after:inset-x-0 after:bottom-0 after:h-0.5 after:origin-left after:bg-ink after:transition-transform after:duration-150 ${
    isActive ? "text-ink after:scale-x-100" : "text-muted hover:text-ink after:scale-x-0 hover:after:scale-x-100"
  }`;

export function Layout() {
  return (
    <div className="flex min-h-screen flex-col">
      <a
        href="#conteudo"
        className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-50 focus:bg-panel focus:px-3 focus:py-2"
      >
        Pular para o conteúdo
      </a>
      <header className="sticky top-0 z-40 border-b border-line bg-bg/90 backdrop-blur">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-3 px-5">
          <div className="flex min-w-0 items-center gap-5 sm:gap-8">
            <span className="flex shrink-0 items-center gap-2 font-semibold tracking-tight whitespace-nowrap text-ink">
              <svg viewBox="0 0 20 20" className="size-5 text-accent" aria-hidden>
                <path d="M2 16 7.5 9.5l3.5 3.5L18 4" fill="none" stroke="currentColor" strokeWidth={2.2} strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              <span className="hidden sm:inline">Analista B3</span>
              <span className="sm:hidden">B3</span>
            </span>
            <nav className="flex gap-4 sm:gap-6">
              <NavLink to="/" end className={link}>
                Perguntas
              </NavLink>
              <NavLink to="/operacao" className={link}>
                Operação
              </NavLink>
            </nav>
          </div>
          <div className="flex shrink-0 items-center gap-2 sm:gap-3">
            <UsageBadge />
            <ThemeToggle />
          </div>
        </div>
      </header>
      <main id="conteudo" className="mx-auto w-full max-w-5xl flex-1 px-5 py-10">
        <Outlet />
      </main>
      <footer className="border-t border-line">
        <div className="mx-auto max-w-5xl px-5 py-5 text-xs text-faint">
          Respostas a partir de documentos públicos da CVM. Não é recomendação de investimento.
        </div>
      </footer>
    </div>
  );
}
