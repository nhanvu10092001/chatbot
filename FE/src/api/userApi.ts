/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 *
 * User LLM Settings and Dynamic Model Discovery API Layer (`/api/user/*`).
 */

import { ProviderModelItem, SupportedProviderItem, UserLLMSettings } from '../types';

export async function fetchUserLLMSettings(apiBase: string): Promise<UserLLMSettings | null> {
  const res = await fetch(`${apiBase}/api/user/llm-settings`, {
    credentials: 'include',
  });
  if (!res.ok) return null;
  return res.json();
}

export async function fetchSupportedProviders(apiBase: string): Promise<SupportedProviderItem[]> {
  const res = await fetch(`${apiBase}/api/user/llm-settings/providers`, {
    credentials: 'include',
  });
  if (!res.ok) return [];
  const data = await res.json().catch(() => ({}));
  return data.providers || [];
}

export async function fetchProviderModels(
  apiBase: string,
  provider: string,
  host?: string,
  apiKey?: string,
): Promise<{ provider: string; models: ProviderModelItem[]; count: number; message: string }> {
  const res = await fetch(`${apiBase}/api/user/llm-settings/models`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({
      provider: provider.trim(),
      host: host ? host.trim() : undefined,
      api_key: apiKey ? apiKey.trim() : undefined,
    }),
  });

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Lỗi HTTP ${res.status}: Không thể lấy danh sách models`);
  }
  return data;
}

export async function saveUserLLMSettings(
  apiBase: string,
  payload: {
    provider: string;
    host?: string;
    api_key?: string;
    model: string;
    models_cache?: ProviderModelItem[];
  },
) {
  const res = await fetch(`${apiBase}/api/user/llm-settings`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(payload),
  });

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || 'Không thể lưu cấu hình LLM.');
  }
  return data;
}

export async function deleteUserLLMSettings(apiBase: string) {
  const res = await fetch(`${apiBase}/api/user/llm-settings`, {
    method: 'DELETE',
    credentials: 'include',
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || 'Không thể xóa cấu hình LLM.');
  }
  return data;
}

export async function activateUserProvider(apiBase: string, provider: string) {
  const res = await fetch(`${apiBase}/api/user/llm-settings/activate`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({ provider }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || 'Không thể kích hoạt nhà cung cấp.');
  }
  return data;
}

export async function deleteUserProvider(apiBase: string, provider: string) {
  const res = await fetch(`${apiBase}/api/user/llm-settings/${encodeURIComponent(provider)}`, {
    method: 'DELETE',
    credentials: 'include',
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || 'Không thể xóa nhà cung cấp.');
  }
  return data;
}

export async function fetchAdminUserApiKey(
  apiBase: string,
  userId: string,
): Promise<{ user_id: string; username: string; provider?: string; host?: string; api_key: string; model?: string } | null> {
  const res = await fetch(`${apiBase}/api/admin/users/${encodeURIComponent(userId)}/api-key`, {
    credentials: 'include',
  });
  if (!res.ok) return null;
  return res.json();
}
