import { ApiError } from "../api/client";

/** What to tell the user for each API failure, in Portuguese. */
export function errorText(error: unknown, limitOf = "perguntas"): string {
  if (error instanceof ApiError) {
    // 429 for questions has three sources, all "too many questions": nginx (a burst
    // from this IP), the API's per-client daily limit, or the shared Gemini quota.
    // The forum passes its own noun ("publicações").
    if (error.status === 429) {
      return `Limite de ${limitOf} atingido.${waitText(error.retryAfter)}`;
    }
    if (error.status === 401) return "Token de administrador inválido.";
    if (error.status === 403) return "ADMIN_TOKEN não está configurado no servidor (.env).";
    if (error.status === 503) return "O serviço de IA não está configurado (falta a chave).";
    if (error.status === 502) return "O Gemini falhou ao responder. Tente de novo em instantes.";
    return error.message;
  }
  return "Não foi possível falar com a API.";
}

function waitText(seconds: number | null): string {
  if (!seconds) return " Tente de novo em instantes.";
  const minutes = Math.ceil(seconds / 60);
  if (minutes < 60) return ` Tente de novo em ${minutes} min.`;
  return ` Tente de novo em ${Math.ceil(minutes / 60)} h.`;
}
