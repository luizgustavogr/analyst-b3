import { useState } from "react";
import { pick } from "../i18n";
import { ask } from "../i18n/ask";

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


/** How to use the page, beside the work: collapsible, and the choice is remembered. */
export function HowToPanel() {
  const t = pick(ask).howto;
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
          <span className="text-accent">?</span> {t.title}
        </span>
        <span className="label flex items-center gap-1.5">
          {open ? t.hide : t.show}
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
            {t.steps.map((step, i) => (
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
            {t.note}
          </p>
        </div>
      )}
    </section>
  );
}
