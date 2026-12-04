import { NavLink, Outlet } from "react-router";
import { UsageBadge } from "./UsageBadge";

const link = ({ isActive }: { isActive: boolean }) =>
  `rounded-md px-3 py-1.5 text-sm ${isActive ? "bg-slate-900 text-white" : "text-slate-600 hover:bg-slate-100"}`;

export function Layout() {
  return (
    <div className="min-h-screen bg-slate-50">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-6">
            <span className="font-semibold text-slate-900">Analista B3</span>
            <nav className="flex gap-1">
              <NavLink to="/" end className={link}>
                Perguntas
              </NavLink>
              <NavLink to="/operacao" className={link}>
                Operação
              </NavLink>
            </nav>
          </div>
          <UsageBadge />
        </div>
      </header>
      <main className="mx-auto max-w-5xl px-4 py-6">
        <Outlet />
      </main>
      <footer className="mx-auto max-w-5xl px-4 pb-6 text-xs text-slate-400">
        Respostas a partir de documentos públicos da CVM. Não é recomendação de investimento.
      </footer>
    </div>
  );
}
