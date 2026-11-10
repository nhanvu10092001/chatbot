/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 *
 * Admin Console API Service Layer (`/api/admin/*`).
 */

import { AdminOverviewStats, UserAdminItem } from '../types';

export type { AdminOverviewStats };

export async function fetchAllAdminConsoleData(apiBase: string) {
  const [usersRes, ovRes, toolsRes, skillsRes] = await Promise.all([
    fetch(`${apiBase}/api/admin/users`),
    fetch(`${apiBase}/api/admin/overview`),
    fetch(`${apiBase}/api/admin/tools`),
    fetch(`${apiBase}/api/admin/skills`),
  ]);

  const users: UserAdminItem[] = usersRes.ok ? (await usersRes.json()).users || [] : [];
  const overview: AdminOverviewStats | null = ovRes.ok ? await ovRes.json() : null;
  const tools: any[] = toolsRes.ok ? (await toolsRes.json()).tools || [] : [];
  const skills: any[] = skillsRes.ok ? (await skillsRes.json()).skills || [] : [];

  return { users, tools, skills, overview };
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
