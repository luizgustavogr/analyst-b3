import { useState } from "react";

type Theme = "system" | "light" | "dark";
const KEY = "analista-b3-theme";
const NEXT: Record<Theme, Theme> = { system: "light", light: "dark", dark: "system" };
const LABEL: Record<Theme, string> = {
  system: "Tema do sistema",
  light: "Tema claro",
  dark: "Tema escuro",
};
const ICON: Record<Theme, string> = {
  // A screen for "follow the system", a sun, a moon.
  system: "M3 5h18v11H3zM8 20h8M12 16v4",
  light: "M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4",
  dark: "M20 14.5A8 8 0 0 1 9.5 4a8 8 0 1 0 10.5 10.5Z",
};

function read(): Theme {
  try {
    const saved = localStorage.getItem(KEY);
    return saved === "light" || saved === "dark" ? saved : "system";
  } catch {
    return "system";
  }
}

/** Cycles system -> light -> dark. "System" removes the override (index.html applies it on load). */
export function ThemeToggle() {
  const [theme, setTheme] = useState<Theme>(read);
  const change = () => {
    const next = NEXT[theme];
    setTheme(next);
    if (next === "system") {
      localStorage.removeItem(KEY);
      delete document.documentElement.dataset.theme;
    } else {
      localStorage.setItem(KEY, next);
      document.documentElement.dataset.theme = next;
    }
  };
  return (
    <button
      type="button"
      onClick={change}
      aria-label={`${LABEL[theme]}. Trocar para ${LABEL[NEXT[theme]].toLowerCase()}`}
      title={LABEL[theme]}
      className="grid size-8 place-items-center rounded-md text-muted transition-colors duration-150 hover:bg-surface hover:text-ink"
    >
      <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
        <path d={ICON[theme]} />
      </svg>
    </button>
  );
}
