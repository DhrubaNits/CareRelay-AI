declare global {
  interface Window { __CARE_RELAY_CONFIG__?: { API_BASE_URL?: string; runtime?: boolean }; }
}

type ApiUrlInputs = {
  runtimeUrl?: string;
  buildUrl?: string;
  isDevelopment: boolean;
};

export function resolveConfiguredApiBaseUrl({ runtimeUrl, buildUrl, isDevelopment }: ApiUrlInputs): string {
  const resolved = runtimeUrl?.trim() || buildUrl?.trim();
  if (resolved) return resolved.replace(/\/+$/, "");
  if (isDevelopment) return "http://localhost:8000";
  throw new Error("The coordination service is not configured.");
}

export function joinApiUrl(baseUrl: string, endpoint: string): string {
  return `${baseUrl.replace(/\/+$/, "")}/${endpoint.replace(/^\/+/, "")}`;
}

export function getApiBaseUrl(): string {
  return resolveConfiguredApiBaseUrl({
    runtimeUrl: window.__CARE_RELAY_CONFIG__?.API_BASE_URL,
    buildUrl: import.meta.env.VITE_API_BASE_URL,
    isDevelopment: import.meta.env.DEV,
  });
}

export function buildApiUrl(endpoint: string): string {
  return joinApiUrl(getApiBaseUrl(), endpoint);
}
