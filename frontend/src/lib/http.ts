const USERNAME_STORAGE_KEY = "papertrail.username";
const PASSWORD_STORAGE_KEY = "papertrail.password";
const LEGACY_KEY_STORAGE_KEY = "papertrail.key";

export const saveCredentials = (username: string, password: string) => {
  sessionStorage.setItem(USERNAME_STORAGE_KEY, username);
  sessionStorage.setItem(PASSWORD_STORAGE_KEY, password);
  sessionStorage.removeItem(LEGACY_KEY_STORAGE_KEY);
};

export const clearCredentials = () => {
  sessionStorage.removeItem(USERNAME_STORAGE_KEY);
  sessionStorage.removeItem(PASSWORD_STORAGE_KEY);
  sessionStorage.removeItem(LEGACY_KEY_STORAGE_KEY);
};

export async function apiFetch(url: string, init: RequestInit = {}) {
  const headers = new Headers(init.headers);
  const username = sessionStorage.getItem(USERNAME_STORAGE_KEY);
  const password = sessionStorage.getItem(PASSWORD_STORAGE_KEY);
  if (username !== null && password !== null) {
    const bytes = new TextEncoder().encode(`${username}:${password}`);
    let binary = "";
    bytes.forEach((byte) => {
      binary += String.fromCharCode(byte);
    });
    headers.set("Authorization", `Basic ${btoa(binary)}`);
  }
  const response = await fetch(url, { ...init, headers });
  if (response.status === 401) {
    clearCredentials();
    window.dispatchEvent(new Event("papertrail:unauthorized"));
  }
  return response;
}
