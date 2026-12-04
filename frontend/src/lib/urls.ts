const CVM_DOMAIN = "cvm.gov.br";

/**
 * The link if it is HTTPS on cvm.gov.br or a subdomain, else null.
 *
 * "Original na CVM" links come from a file CVM publishes, through our database:
 * data, not code. React 19 already blocks `javascript:` URLs, but any https link
 * would still be followed, so a bad row could send users to a phishing page. The
 * backend drops such rows on collection (app/cvm/client.py); this is the same
 * check where the link is used. Parsing with URL, not matching text: in
 * "https://cvm.gov.br@evil.com" the host is evil.com.
 */
export function cvmUrl(url: string): string | null {
  let parsed: URL;
  try {
    parsed = new URL(url);
  } catch {
    return null;
  }
  const host = parsed.hostname.toLowerCase();
  const isCvm = host === CVM_DOMAIN || host.endsWith(`.${CVM_DOMAIN}`);
  return parsed.protocol === "https:" && isCvm ? parsed.href : null;
}
