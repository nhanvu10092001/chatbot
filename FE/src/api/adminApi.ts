/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 *
 * Admin Console API Service Layer (`/api/admin/*`).
 */

import { ApiKeyAdminItem, UpstreamModelItem, UserAdminItem } from '../types';

export interface AdminSettingsPayload {
  upstream_url?: string;
  provider?: string;
  default_model?: string;
  temperature?: number;
  api_key?: string;
  clear_api_key?: boolean;
}

export interface AdminSettingsResponse {
  upstream_url: string;
  provider: string;
  default_model: string;
  temperature: number;
  recursion_limit?: number;
  has_api_key?: boolean;
  api_key_masked?: string;
}

export interface AdminOverviewStats {
  active_keys?: number;
  total_keys?: number;
  enabled_models?: number;
  total_models?: number;
  total_requests?: number;
  indexed_files?: number;
  memories_count?: number;
  tasks_count?: number;
  projects_count?: number;
  users_count?: number;
  [key: string]: any;
}

export async function fetchAllAdminConsoleData(apiBase: string) {
  const [usersRes, keysRes, modelsRes, ovRes, setRes, toolsRes, skillsRes] = await Promise.all([
    fetch(`${apiBase}/api/admin/users`),
    fetch(`${apiBase}/api/admin/api-keys`),
    fetch(`${apiBase}/api/admin/models`),
    fetch(`${apiBase}/api/admin/overview`),
    fetch(`${apiBase}/api/admin/settings`),
    fetch(`${apiBase}/api/admin/tools`),
    fetch(`${apiBase}/api/admin/skills`),
  ]);

  const users: UserAdminItem[] = usersRes.ok ? (await usersRes.json()).users || [] : [];
  const apiKeys: ApiKeyAdminItem[] = keysRes.ok ? (await keysRes.json()).api_keys || [] : [];
  const models: UpstreamModelItem[] = modelsRes.ok ? (await modelsRes.json()).models || [] : [];
  const overview: any = ovRes.ok ? await ovRes.json() : null;
  const settings: AdminSettingsResponse | null = setRes.ok ? await setRes.json() : null;
  const tools: any[] = toolsRes.ok ? (await toolsRes.json()).tools || [] : [];
  const skills: any[] = skillsRes.ok ? (await skillsRes.json()).skills || [] : [];

  return { users, apiKeys, models, overview, settings, tools, skills };
}

export async function syncAdminModels(apiBase: string) {
  const res = await fetch(`${apiBase}/api/admin/models/sync`, { method: 'POST' });
  if (!res.ok) throw new Error('Failed to sync models from upstream proxy');
  return res.json();
}

export async function createAdminApiKey(
  apiBase: string,
  payload: {
    name: string;
    role: 'user' | 'admin';
    allowed_models: string[];
    default_model: string;
    custom_key?: string;
  }
) {
  return fetch(`${apiBase}/api/admin/api-keys`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export async function updateAdminApiKey(
  apiBase: string,
  keyId: string,
  patch: Record<string, any>
) {
  return fetch(`${apiBase}/api/admin/api-keys/${keyId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  });
}

export async function deleteAdminApiKey(apiBase: string, keyId: string) {
  return fetch(`${apiBase}/api/admin/api-keys/${keyId}`, { method: 'DELETE' });
}

export async function createAdminUser(
  apiBase: string,
  payload: {
    username: string;
    email: string;
    full_name: string;
    password: string;
    role: 'user' | 'admin';
    allowed_models: string[];
    allowed_tools?: string[];
    allowed_skills?: string[];
  }
) {
  return fetch(`${apiBase}/api/admin/users`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export async function updateAdminUser(
  apiBase: string,
  userId: string,
  patch: Record<string, any>
) {
  return fetch(`${apiBase}/api/admin/users/${userId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  });
}

export async function deleteAdminUser(apiBase: string, userId: string) {
  return fetch(`${apiBase}/api/admin/users/${userId}`, { method: 'DELETE' });
}

export async function updateAdminModel(
  apiBase: string,
  modelId: string,
  patch: Partial<{ is_enabled: boolean; supports_thinking: boolean; display_name: string }>
) {
  return fetch(`${apiBase}/api/admin/models/${encodeURIComponent(modelId)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(patch),
  });
}

export async function saveAdminRuntimeSettings(
  apiBase: string,
  payload: AdminSettingsPayload
) {
  return fetch(`${apiBase}/api/admin/settings`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}

export async function testAdminUpstreamConnection(
  apiBase: string,
  payload: AdminSettingsPayload
) {
  return fetch(`${apiBase}/api/admin/settings/test`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
}
