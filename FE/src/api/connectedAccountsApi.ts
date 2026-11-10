/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 *
 * Connected Accounts API Client Layer (`/api/accounts/*`).
 */

import { ConnectAccountResponse, IntegrationAppItem } from '../types';

export async function fetchUserIntegrations(apiBase: string): Promise<IntegrationAppItem[]> {
  const res = await fetch(`${apiBase}/api/accounts/integrations`, {
    credentials: 'include',
  });
  if (!res.ok) {
    throw new Error(`Không thể tải danh sách tài khoản liên kết: HTTP ${res.status}`);
  }
  const data = await res.json();
  return data.apps || [];
}

export async function connectAccount(
  apiBase: string,
  appName: string,
  callbackUrl?: string,
): Promise<ConnectAccountResponse> {
  const res = await fetch(`${apiBase}/api/accounts/${encodeURIComponent(appName)}/connect`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({ callback_url: callbackUrl }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Khởi tạo kết nối thất bại: HTTP ${res.status}`);
  }
  return data;
}

export async function verifyAccount(
  apiBase: string,
  appName: string,
  connectionId?: string,
): Promise<{ success: boolean; message: string }> {
  const res = await fetch(`${apiBase}/api/accounts/${encodeURIComponent(appName)}/verify`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({ connection_id: connectionId }),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Xác thực tài khoản thất bại: HTTP ${res.status}`);
  }
  return data;
}

export async function disconnectAccount(
  apiBase: string,
  appName: string,
): Promise<{ success: boolean; message: string }> {
  const res = await fetch(`${apiBase}/api/accounts/${encodeURIComponent(appName)}`, {
    method: 'DELETE',
    credentials: 'include',
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || `Ngắt kết nối thất bại: HTTP ${res.status}`);
  }
  return data;
}
