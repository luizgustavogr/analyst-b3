import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach, beforeEach } from "vitest";
import { setLang } from "../i18n";

// The older tests read Portuguese; a test that wants English switches on its own.
beforeEach(() => setLang("pt"));

// Without Vitest globals, Testing Library can't register its own cleanup.
afterEach(cleanup);
