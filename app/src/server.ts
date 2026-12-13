// Where the Chesstor server lives. The laptop's IP changes with the network, so the phone app lets the player type
// it once (Board setup screen) and remembers it, instead of rebuilding the app with a new VITE_API_URL.
const KEY = "chesstor.server";
const BUILD_DEFAULT: string = (import.meta.env.VITE_API_URL as string | undefined) ?? "";

/** "10.0.0.5" -> "http://10.0.0.5:8000"; keeps an explicit scheme and port; "" stays "" (same origin). */
export function normalizeServer(input: string): string {
  let s = input.trim().replace(/\/+$/, "");
  if (!s) return "";
  if (!/^https?:\/\//i.test(s)) s = `http://${s}`;
  const url = new URL(s);
  if (!url.port && url.protocol === "http:") url.port = "8000";
  return `${url.protocol}//${url.host}`;
}

function stored(): string | null {
  try {
    return localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

/** Base URL for API calls: the address the player saved, else the one the app was built with. */
export function serverBase(): string {
  return stored() ?? BUILD_DEFAULT;
}

export function saveServer(address: string): void {
  localStorage.setItem(KEY, normalizeServer(address));
}

export function clearServer(): void {
  localStorage.removeItem(KEY);
}

/** Short form for display: "10.0.0.5:8000", or "this device" when the app and server share an origin. */
export function serverLabel(base: string = serverBase()): string {
  return base ? base.replace(/^https?:\/\//, "") : "this device";
}

/** True if a Chesstor server answers /api/health at this address within a few seconds. */
export async function pingServer(base: string, timeoutMs = 4000): Promise<boolean> {
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeoutMs);
  try {
    const res = await fetch(`${base}/api/health`, { signal: ctl.signal });
    return res.ok;
  } catch {
    return false;
  } finally {
    clearTimeout(timer);
  }
}
