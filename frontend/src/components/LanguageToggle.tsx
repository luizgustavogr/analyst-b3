import { setLang, useLang } from "../i18n";

/** EN / PT, beside the theme button. The current language is lit; the other is a click away. */
export function LanguageToggle() {
  const lang = useLang();
  const next = lang === "en" ? "pt" : "en";
  return (
    <button
      type="button"
      onClick={() => setLang(next)}
      // Each label in its own language, so whoever needs the switch can read it.
      aria-label={lang === "en" ? "Mudar para português" : "Switch to English"}
      title={lang === "en" ? "Português" : "English"}
      className="flex h-8 items-center gap-1 rounded-md px-1.5 font-mono text-[0.6875rem] tracking-[0.06em] text-muted transition-colors duration-150 hover:bg-surface hover:text-ink"
    >
      <span className={lang === "en" ? "font-semibold text-accent" : ""}>EN</span>
      <span aria-hidden className="text-line-strong">
        /
      </span>
      <span className={lang === "pt" ? "font-semibold text-accent" : ""}>PT</span>
    </button>
  );
}
