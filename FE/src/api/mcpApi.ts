/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 *
 * User MCP Servers API Client Layer (`/api/user/mcp-servers/*`).
 */

import { UserMCPServerItem } from '../types';

export interface CreateMCPServerPayload {
  name: string;
  description?: string;
  transport_type: string;
  url?: string;
  command?: string;
  args?: string[];
  headers?: Record<string, string>;
  is_active?: boolean;
  auto_sync?: boolean;
}

export interface UpdateMCPServerPayload {
  name?: string;
  description?: string;
  transport_type?: string;
  url?: string;
  command?: string;
  args?: string[];
  headers?: Record<string, string>;
  is_active?: boolean;
}

export interface TestMCPConnectionPayload {
  transport_type: string;
  url?: string;
  command?: string;
  args?: string[];
  headers?: Record<string, string>;
}

export interface TestMCPConnectionResult {
  success: boolean;
  message: string;
  tools_count: number;
  tools: Array<{
    name: string;
    description: string;
    input_schema?: Record<string, any>;
  }>;
}

export async function fetchUserMCPServers(apiBase: string): Promise<UserMCPServerItem[]> {
  const res = await fetch(`${apiBase}/api/user/mcp-servers`, {
    credentials: 'include',
  });
  if (!res.ok) {
    throw new Error(`Failed to fetch MCP servers: HTTP ${res.status}`);
  }
  return res.json();
}

export async function testMCPServerConnection(
  apiBase: string,
  payload: TestMCPConnectionPayload,
): Promise<TestMCPConnectionResult> {
  const res = await fetch(`${apiBase}/api/user/mcp-servers/test`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(payload),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Connection test failed: HTTP ${res.status}`);
  }
  return data;
}

export async function createMCPServer(
  apiBase: string,
  payload: CreateMCPServerPayload,
): Promise<UserMCPServerItem> {
  const res = await fetch(`${apiBase}/api/user/mcp-servers`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(payload),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Failed to create MCP server: HTTP ${res.status}`);
  }
  return data;
}

export async function updateMCPServer(
  apiBase: string,
  serverId: string,
  payload: UpdateMCPServerPayload,
): Promise<UserMCPServerItem> {
  const res = await fetch(`${apiBase}/api/user/mcp-servers/${serverId}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify(payload),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Failed to update MCP server: HTTP ${res.status}`);
  }
  return data;
}

export async function deleteMCPServer(apiBase: string, serverId: string): Promise<void> {
  const res = await fetch(`${apiBase}/api/user/mcp-servers/${serverId}`, {
    method: 'DELETE',
    credentials: 'include',
  });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(data.detail || `Failed to delete MCP server: HTTP ${res.status}`);
  }
}

export async function syncMCPServer(
  apiBase: string,
  serverId: string,
): Promise<{ success: boolean; message: string; server: UserMCPServerItem }> {
  const res = await fetch(`${apiBase}/api/user/mcp-servers/${serverId}/sync`, {
    method: 'POST',
    credentials: 'include',
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Failed to sync MCP server: HTTP ${res.status}`);
  }
  return data;
}

export async function toggleMCPServer(
  apiBase: string,
  serverId: string,
  isActive: boolean,
): Promise<UserMCPServerItem> {
  const res = await fetch(`${apiBase}/api/user/mcp-servers/${serverId}/toggle`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({ is_active: isActive }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Failed to toggle MCP server: HTTP ${res.status}`);
  }
  return data;
}

export async function toggleMCPTool(
  apiBase: string,
  serverId: string,
  toolName: string,
  isEnabled: boolean,
): Promise<UserMCPServerItem> {
  const res = await fetch(
    `${apiBase}/api/user/mcp-servers/${serverId}/tools/${encodeURIComponent(toolName)}/toggle`,
    {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      credentials: 'include',
      body: JSON.stringify({ is_enabled: isEnabled }),
    },
  );
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Failed to toggle MCP tool: HTTP ${res.status}`);
  }
  return data;
}
