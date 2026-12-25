const STORAGE_KEY = "papertrail.key";

export const saveKey = (key: string) =>
  sessionStorage.setItem(STORAGE_KEY, key);

export const clearKey = () => sessionStorage.removeItem(STORAGE_KEY);

export async function apiFetch(url: string, init: RequestInit = {}) {
  const headers = new Headers(init.headers);
  const key = sessionStorage.getItem(STORAGE_KEY);
  if (key) headers.set("Authorization", `Bearer ${key}`);
  const response = await fetch(url, { ...init, headers });
  if (response.status === 401) {
    clearKey();
    window.dispatchEvent(new Event("papertrail:unauthorized"));
  }
  return response;
}
