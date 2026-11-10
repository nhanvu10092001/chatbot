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
let registeredOnRefreshed: ((session: AuthSession) => void) | undefined;
let registeredOnExpired: (() => void) | undefined;

export function getAccessToken(): string | null {
  return inMemoryAccessToken;
}

export function setAccessToken(token: string | null | undefined): void {
  inMemoryAccessToken = token && token.trim() ? token.trim() : null;
}

export function clearAccessToken(): void {
  inMemoryAccessToken = null;
}

export function notifySessionExpired(localOnExpired?: () => void): void {
  clearAccessToken();
  if (localOnExpired) {
    localOnExpired();
  }
  if (registeredOnExpired && registeredOnExpired !== localOnExpired) {
    registeredOnExpired();
  }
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
    const sharedResult = await refreshPromise;
    if (sharedResult?.access_token) {
      if (onRefreshed && onRefreshed !== registeredOnRefreshed) {
        onRefreshed(sharedResult);
      }
    } else {
      notifySessionExpired(onExpired);
    }
    return sharedResult;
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
        notifySessionExpired(onExpired);
        return null;
      }
      const data = (await res.json()) as AuthSession;
      if (data && data.access_token) {
        setAccessToken(data.access_token);
        if (onRefreshed) onRefreshed(data);
        if (registeredOnRefreshed && registeredOnRefreshed !== onRefreshed) {
          registeredOnRefreshed(data);
        }
        return data;
      }
      notifySessionExpired(onExpired);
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
  if (onRefreshed) registeredOnRefreshed = onRefreshed;
  if (onExpired) registeredOnExpired = onExpired;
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
      urlStr.includes('/api/auth/logout') ||
      urlStr.includes('/api/auth/forgot-password') ||
      urlStr.includes('/api/auth/reset-password');

    // External credential validation endpoints (testing external provider models / API keys) must NEVER expire the user's app session
    const isExternalValidationEndpoint =
      urlStr.includes('/api/user/llm-settings/models') ||
      urlStr.includes('/api/verify-key') ||
      urlStr.includes('/api/admin/models/sync');

    const headers = new Headers(init?.headers || {});
    if (!isPublicAuthEndpoint) {
      headers.set('X-Browser-Session', '1');
    }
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

    if (response.status === 401 && !isPublicAuthEndpoint && !isExternalValidationEndpoint) {
      const refreshed = await refreshAccessToken(
        apiBase,
        registeredOnRefreshed,
        registeredOnExpired
      );
      if (refreshed?.access_token) {
        const retryHeaders = new Headers(init?.headers || {});
        retryHeaders.set('X-Browser-Session', '1');
        retryHeaders.set('Authorization', `Bearer ${refreshed.access_token}`);
        if (retryHeaders.has('X-API-Key')) {
          retryHeaders.set('X-API-Key', refreshed.access_token);
        }
        const retryRes = await nativeFetch(input, {
          ...init,
          headers: retryHeaders,
          credentials: 'include',
        });
        if (retryRes.status === 401) {
          notifySessionExpired();
        }
        return retryRes;
      } else {
        notifySessionExpired();
      }
    }

    return response;
  };
}
