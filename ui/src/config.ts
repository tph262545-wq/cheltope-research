/** Runtime settings that differ between local dev and research.cheltope.online. */

export const PRODUCT_NAME = "Cheltope Company Research";
export const SITE_URL = "https://cheltope.online";
export const GITHUB_URL = "https://github.com/tph262545-wq/cheltope-research";
export const UPSTREAM_URL = "https://github.com/guy-hartstein/company-research-agent";

/**
 * API origin. Set VITE_API_URL at build time.
 * An empty value in a production build uses the same origin, which is what
 * `docker compose -f docker-compose.prod.yml` serves.
 */
export function apiBaseUrl(): string {
  const configured = (import.meta.env.VITE_API_URL ?? "").trim().replace(/\/$/, "");
  if (configured) return configured;
  return import.meta.env.DEV ? "http://localhost:8000" : "";
}
