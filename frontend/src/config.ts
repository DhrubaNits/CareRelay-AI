declare global {
  interface Window { __CARE_RELAY_CONFIG__?: { API_BASE_URL?: string; runtime?: boolean }; }
}

const runtimeUrl = window.__CARE_RELAY_CONFIG__?.API_BASE_URL?.trim();
const buildUrl = import.meta.env.VITE_API_BASE_URL?.trim();
const localDefault = window.__CARE_RELAY_CONFIG__?.runtime ? "" : "http://localhost:8000";
export const API_BASE_URL = (runtimeUrl || buildUrl || localDefault).replace(/\/+$/, "");
