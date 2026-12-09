export const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

const TOKEN_KEY = "snapit_token";

export function getStoredToken() {
  try {
    return window.localStorage.getItem(TOKEN_KEY);
  } catch {
    return null;
  }
}

export function storeToken(token) {
  try {
    if (token) window.localStorage.setItem(TOKEN_KEY, token);
    else window.localStorage.removeItem(TOKEN_KEY);
  } catch {
    /* storage blocked — session just won't persist */
  }
}

/**
 * Small fetch wrapper: JSON in/out, optional bearer token, and errors that
 * carry the backend's `detail` message (and HTTP status) for display.
 */
export async function api(path, { method = "GET", body, token } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (token) headers.Authorization = `Bearer ${token}`;

  const res = await fetch(`${API_URL}${path}`, {
    method,
    headers,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail = Array.isArray(data.detail)
      ? data.detail.map((d) => d.msg).join(", ")
      : data.detail;
    const err = new Error(detail || `Request failed (${res.status})`);
    err.status = res.status;
    throw err;
  }
  return data;
}

// ---- Claim tokens: proof that this browser created an anonymous link ----
const CLAIMS_KEY = "snapit_claims";

export function getClaims() {
  try {
    return JSON.parse(window.localStorage.getItem(CLAIMS_KEY) || "{}");
  } catch {
    return {};
  }
}

export function saveClaim(shortId, token) {
  try {
    const all = getClaims();
    all[shortId] = token;
    window.localStorage.setItem(CLAIMS_KEY, JSON.stringify(all));
  } catch {}
}

export function removeClaims(shortIds) {
  try {
    const all = getClaims();
    shortIds.forEach((id) => delete all[id]);
    window.localStorage.setItem(CLAIMS_KEY, JSON.stringify(all));
  } catch {}
}
