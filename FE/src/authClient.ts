/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 *
 * Zero-Trust Frontend Auth Client:
 * - Stores short-lived JWT Access Token strictly in RAM (never in localStorage)
 * - Uses HttpOnly `claude_refresh_token` cookie for silent session rotation via `/api/auth/refresh`
 * - Automatically injects `Authorization: Bearer <token>` and `credentials: 'include'` into all `/api/*` requests
 * - Deduplicates concurrent 401 token refreshes and retries the original request seamlessly
 */

import { AuthSession } from './types';

let inMemoryAccessToken: string | null = null;
let refreshPromise: Promise<AuthSession | null> | null = null;
let interceptorInstalled = false;

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

export function setAccessToken(token: string | null | undefined): void {
  inMemoryAccessToken = token && token.trim() ? token.trim() : null;
}

export function clearAccessToken(): void {
  inMemoryAccessToken = null;
}

export function withAuthUrl(url: string): string {
  if (!url) return url;
  const token = getAccessToken();
  if (!token) return url;
  if (url.includes('token=') || url.includes('api_key=')) return url;
  const sep = url.includes('?') ? '&' : '?';
  return `${url}${sep}token=${encodeURIComponent(token)}`;
}

const nativeFetch: typeof window.fetch = window.fetch.bind(window);

export async function refreshAccessToken(
  apiBase: string,
  onRefreshed?: (session: AuthSession) => void,
  onExpired?: () => void
): Promise<AuthSession | null> {
  if (refreshPromise) {
    return refreshPromise;
  }

  refreshPromise = (async () => {
    try {
      const res = await nativeFetch(`${apiBase}/api/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({}),
      });
      if (!res.ok) {
        clearAccessToken();
        if (onExpired) onExpired();
        return null;
      }
      const data = (await res.json()) as AuthSession;
      if (data && data.access_token) {
        setAccessToken(data.access_token);
        if (onRefreshed) onRefreshed(data);
        return data;
      }
      clearAccessToken();
      if (onExpired) onExpired();
      return null;
    } catch {
      return null;
    } finally {
      refreshPromise = null;
    }
  })();

  return refreshPromise;
}

export function installAuthFetchInterceptor(
  apiBase: string,
  onRefreshed?: (session: AuthSession) => void,
  onExpired?: () => void
): void {
  if (interceptorInstalled) return;
  interceptorInstalled = true;

  window.fetch = async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const urlStr =
      typeof input === 'string'
        ? input
        : input instanceof URL
        ? input.toString()
        : input.url;

    const isApiCall =
      urlStr.startsWith('/api/') ||
      (apiBase && urlStr.startsWith(`${apiBase}/api/`)) ||
      urlStr.includes('/api/');

    if (!isApiCall) {
      return nativeFetch(input, init);
    }

    const isPublicAuthEndpoint =
      urlStr.includes('/api/auth/login') ||
      urlStr.includes('/api/auth/register') ||
      urlStr.includes('/api/auth/refresh') ||
      urlStr.includes('/api/auth/logout');

    const headers = new Headers(init?.headers || {});
    const token = getAccessToken();
    if (token && !headers.has('Authorization')) {
      headers.set('Authorization', `Bearer ${token}`);
    }

    const finalInit: RequestInit = {
      ...init,
      headers,
      credentials: init?.credentials || 'include',
    };

    const response = await nativeFetch(input, finalInit);

    if (response.status === 401 && !isPublicAuthEndpoint) {
      const refreshed = await refreshAccessToken(apiBase, onRefreshed, onExpired);
      if (refreshed?.access_token) {
        const retryHeaders = new Headers(init?.headers || {});
        retryHeaders.set('Authorization', `Bearer ${refreshed.access_token}`);
        return nativeFetch(input, {
          ...init,
          headers: retryHeaders,
          credentials: 'include',
        });
      }
    }

    return response;
  };
}
