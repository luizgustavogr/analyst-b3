import type { ReactNode } from "react";
import { AskSessionContext, useAskSessionState } from "../lib/askSession";

/** Holds the Perguntas page's state above the routes (see useAskSessionState). */
export function AskSessionProvider({ children }: { children: ReactNode }) {
  return <AskSessionContext value={useAskSessionState()}>{children}</AskSessionContext>;
}
