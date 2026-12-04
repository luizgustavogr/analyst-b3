/** The admin token typed on the Operação page. It lives in sessionStorage: it is
 * gone when the tab closes. The forum sends it too, so the operator replies as
 * staff and gets the moderation buttons. */
export const ADMIN_TOKEN_KEY = "analista-b3-admin-token";

export function readAdminToken(): string {
  try {
    return sessionStorage.getItem(ADMIN_TOKEN_KEY) ?? "";
  } catch {
    return "";
  }
}
