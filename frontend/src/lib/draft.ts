import type { Mode } from "../components/QuestionForm";
import type { Company } from "./companies";

/** What the user is typing: the question, the mode and the company picked for suggestions. */
export interface Draft {
  question: string;
  mode: Mode;
  company: Company | null;
}

export const EMPTY_DRAFT: Draft = { question: "", mode: "ask", company: null };
