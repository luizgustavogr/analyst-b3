import { ApiError } from "../api/client";

/** What to tell the user for each API failure, in Portuguese. */
export function errorText(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === 429) {
      const wait = error.retryAfter
        ? ` Tente de novo em ${Math.ceil(error.retryAfter / 60)} min.`
        : "";
      return `Limite gratuito de chamadas ao Gemini atingido.${wait}`;
    }
    if (error.status === 401) return "Token de administrador inválido.";
    if (error.status === 403) return "ADMIN_TOKEN não está configurado no servidor (.env).";
    if (error.status === 503) return "O serviço de IA não está configurado (falta a chave).";
    if (error.status === 502) return "O Gemini falhou ao responder. Tente de novo em instantes.";
    return error.message;
  }
  return "Não foi possível falar com a API.";
}
