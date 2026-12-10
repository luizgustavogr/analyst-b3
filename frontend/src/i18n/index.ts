import { useSyncExternalStore } from "react";

/**
 * The interface language. English by default (the site is shown abroad); the choice
 * is remembered in this browser. Texts live next to each other in this folder, one
 * module per area, each with `pt` and `en` of the same type: a text missing in one
 * language fails the build.
 *
 * Switching remounts the routes (see main.tsx), so every component and helper reads
 * the new language on its next render; questions and answers in progress live above
 * the routes and survive the switch.
 */
export type Lang = "en" | "pt";

const KEY = "analista-b3-lang";

function read(): Lang {
  try {
    return localStorage.getItem(KEY) === "pt" ? "pt" : "en";
  } catch {
    return "en";
  }
}

let current: Lang = read();
const listeners = new Set<() => void>();

function applyToDocument() {
  if (typeof document !== "undefined") document.documentElement.lang = current === "pt" ? "pt-BR" : "en";
}
applyToDocument();

export function getLang(): Lang {
  return current;
}

export function setLang(next: Lang) {
  if (next === current) return;
  current = next;
  try {
    localStorage.setItem(KEY, next);
  } catch {
    // Private mode: the choice lasts until the tab closes.
  }
  applyToDocument();
  for (const listener of listeners) listener();
}

/** The current language, re-rendering the caller when it changes. */
export function useLang(): Lang {
  return useSyncExternalStore(
    (onChange) => {
      listeners.add(onChange);
      return () => listeners.delete(onChange);
    },
    getLang,
    getLang,
  );
}

/** For Intl and toLocaleString: numbers and dates in the reader's convention. */
export function locale(): string {
  return current === "pt" ? "pt-BR" : "en-US";
}

/** Picks the current language's texts from an area module ({ pt, en }). */
export function pick<T>(texts: { pt: T; en: T }): T {
  return texts[current];
}
