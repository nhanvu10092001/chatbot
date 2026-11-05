/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useEffect } from 'react';
import {
  X,
  ShieldCheck,
  KeyRound,
  Cpu,
  Sliders,
  BarChart3,
  Plus,
  RefreshCw,
  Check,
  Copy,
  Trash2,
  Edit3,
  Brain,
  Eye,
  CheckSquare,
  Square as SquareIcon,
  LogIn,
  Loader2,
  Users,
  Lock,
  Unlock,
  UserPlus,
} from 'lucide-react';
import { ApiKeyAdminItem, UpstreamModelItem, UserAdminItem } from '../types';

interface AdminDashboardModalProps {
  isOpen: boolean;
  onClose: () => void;
  apiBase: string;
  onModelsOrKeysUpdated: () => void;
  onSwitchActiveApiKey?: (apiKey: string) => void;
}

export default function AdminDashboardModal({
  isOpen,
  onClose,
  apiBase,
  onModelsOrKeysUpdated,
  onSwitchActiveApiKey,
}: AdminDashboardModalProps) {
  const [activeTab, setActiveTab] = useState<'users' | 'api-keys' | 'models' | 'settings' | 'overview'>('users');
  const [users, setUsers] = useState<UserAdminItem[]>([]);
  const [apiKeys, setApiKeys] = useState<ApiKeyAdminItem[]>([]);
  const [models, setModels] = useState<UpstreamModelItem[]>([]);
  const [overview, setOverview] = useState<any>(null);
  const [upstreamUrl, setUpstreamUrl] = useState('http://localhost:8080');
  const [defaultModel, setDefaultModel] = useState('claude-sonnet-4-6');
  const [temperature, setTemperature] = useState(0.7);

  const [isLoading, setIsLoading] = useState(false);
  const [isSyncing, setIsSyncing] = useState(false);
  const [copiedKeyId, setCopiedKeyId] = useState<string | null>(null);
  const [statusBanner, setStatusBanner] = useState<string | null>(null);

  // Create User Form State
  const [isUserFormOpen, setIsUserFormOpen] = useState(false);
  const [newUserUsername, setNewUserUsername] = useState('');
  const [newUserEmail, setNewUserEmail] = useState('');
  const [newUserFullName, setNewUserFullName] = useState('');
  const [newUserPassword, setNewUserPassword] = useState('');
  const [newUserRole, setNewUserRole] = useState<'user' | 'admin'>('user');

  // Create / Edit API Key Form State
  const [isKeyFormOpen, setIsKeyFormOpen] = useState(false);
  const [editingKeyId, setEditingKeyId] = useState<string | null>(null);
  const [keyName, setKeyName] = useState('');
  const [keyRole, setKeyRole] = useState<'user' | 'admin'>('user');
  const [customKeyValue, setCustomKeyValue] = useState('');
  const [grantAllModels, setGrantAllModels] = useState(false);
  const [selectedModelIds, setSelectedModelIds] = useState<string[]>([]);
  const [keyDefaultModel, setKeyDefaultModel] = useState('claude-sonnet-4-6');

  const fetchAllAdminData = async () => {
    setIsLoading(true);
    try {
      const [usersRes, keysRes, modelsRes, ovRes, setRes] = await Promise.all([
        fetch(`${apiBase}/api/admin/users`),
        fetch(`${apiBase}/api/admin/api-keys`),
        fetch(`${apiBase}/api/admin/models`),
        fetch(`${apiBase}/api/admin/overview`),
        fetch(`${apiBase}/api/admin/settings`),
      ]);
      if (usersRes.ok) {
        const ud = await usersRes.json();
        setUsers(ud.users || []);
      }
      if (keysRes.ok) {
        const kd = await keysRes.json();
        setApiKeys(kd.api_keys || []);
      }
      if (modelsRes.ok) {
        const md = await modelsRes.json();
        setModels(md.models || []);
      }
      if (ovRes.ok) {
        setOverview(await ovRes.json());
      }
      if (setRes.ok) {
        const sd = await setRes.json();
        setUpstreamUrl(sd.upstream_url || 'http://localhost:8080');
        setDefaultModel(sd.default_model || 'claude-sonnet-4-6');
        setTemperature(sd.temperature ?? 0.7);
      }
    } catch (e) {
      console.error('Failed to load admin console data:', e);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    if (isOpen) {
      fetchAllAdminData();
    }
  }, [isOpen]);

  if (!isOpen) return null;

  const showNotice = (msg: string) => {
    setStatusBanner(msg);
    setTimeout(() => setStatusBanner(null), 3200);
  };

  const handleSyncModelsFromProxy = async () => {
    setIsSyncing(true);
    try {
      const res = await fetch(`${apiBase}/api/admin/models/sync`, { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        setModels(data.models || []);
        showNotice(`Đã đồng bộ ${data.synced_count} models trực tiếp từ ${data.upstream_url}/v1/models!`);
        onModelsOrKeysUpdated();
        fetchAllAdminData();
      }
    } catch (e) {
      console.error('Model sync failed:', e);
    } finally {
      setIsSyncing(false);
    }
  };

  const openCreateKeyForm = () => {
    setEditingKeyId(null);
    setKeyName('');
    setKeyRole('user');
    setCustomKeyValue('');
    setGrantAllModels(false);
    const defaultChecked = models.slice(0, 5).map((m) => m.id);
    setSelectedModelIds(defaultChecked);
    setKeyDefaultModel(defaultChecked[0] || 'claude-sonnet-4-6');
    setIsKeyFormOpen(true);
  };

  const openEditKeyForm = (item: ApiKeyAdminItem) => {
    setEditingKeyId(item.id);
    setKeyName(item.name);
    setKeyRole(item.role);
    setCustomKeyValue(item.key_value);
    const isAll = item.allowed_models.includes('*');
    setGrantAllModels(isAll);
    setSelectedModelIds(isAll ? models.map((m) => m.id) : [...item.allowed_models]);
    setKeyDefaultModel(item.default_model || models[0]?.id || 'claude-sonnet-4-6');
    setIsKeyFormOpen(true);
  };

  const toggleModelSelectionForKey = (modelId: string) => {
    setSelectedModelIds((prev) => {
      const next = prev.includes(modelId) ? prev.filter((id) => id !== modelId) : [...prev, modelId];
      if (!next.includes(keyDefaultModel) && next.length > 0) {
        setKeyDefaultModel(next[0]);
      }
      return next;
    });
  };

  const handleSaveApiKey = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!keyName.trim()) return;
    const allowed = grantAllModels ? ['*'] : selectedModelIds;
    const effectiveDefault =
      grantAllModels || allowed.includes(keyDefaultModel)
        ? keyDefaultModel
        : allowed[0] || 'claude-sonnet-4-6';

    try {
      if (editingKeyId) {
        const res = await fetch(`${apiBase}/api/admin/api-keys/${editingKeyId}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            name: keyName.trim(),
            role: keyRole,
            allowed_models: allowed,
            default_model: effectiveDefault,
          }),
        });
        if (res.ok) {
          showNotice(`Đã cập nhật phân quyền model cho API Key "${keyName}"!`);
        }
      } else {
        const res = await fetch(`${apiBase}/api/admin/api-keys`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            name: keyName.trim(),
            role: keyRole,
            allowed_models: allowed,
            default_model: effectiveDefault,
            custom_key: customKeyValue.trim() || undefined,
          }),
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          alert(err.detail || 'Không thể tạo API Key');
          return;
        }
        showNotice(`Đã tạo API Key "${keyName}" thành công!`);
      }
      setIsKeyFormOpen(false);
      await fetchAllAdminData();
      onModelsOrKeysUpdated();
    } catch (e) {
      console.error('Failed saving API key:', e);
    }
  };

  const handleToggleKeyActive = async (item: ApiKeyAdminItem) => {
    await fetch(`${apiBase}/api/admin/api-keys/${item.id}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ is_active: !item.is_active }),
    });
    await fetchAllAdminData();
    onModelsOrKeysUpdated();
  };

  const handleDeleteKey = async (id: string) => {
    await fetch(`${apiBase}/api/admin/api-keys/${id}`, { method: 'DELETE' });
    await fetchAllAdminData();
    onModelsOrKeysUpdated();
  };

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await fetch(`${apiBase}/api/admin/users`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          username: newUserUsername.trim(),
          email: newUserEmail.trim(),
          full_name: newUserFullName.trim(),
          password: newUserPassword,
          role: newUserRole,
          allowed_models: ['*'],
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        alert(err.detail || 'Không thể tạo tài khoản người dùng.');
        return;
      }
      showNotice(`Đã tạo người dùng "${newUserUsername}" thành công!`);
      setIsUserFormOpen(false);
      setNewUserUsername('');
      setNewUserEmail('');
      setNewUserFullName('');
      setNewUserPassword('');
      setNewUserRole('user');
      await fetchAllAdminData();
    } catch (e) {
      console.error('Failed creating user:', e);
    }
  };

  const handleUpdateUser = async (userId: string, patch: Record<string, any>, notice?: string) => {
    const res = await fetch(`${apiBase}/api/admin/users/${userId}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    });
    if (res.ok) {
      if (notice) showNotice(notice);
      await fetchAllAdminData();
      onModelsOrKeysUpdated();
    } else {
      const err = await res.json().catch(() => ({}));
      alert(err.detail || 'Cập nhật thất bại');
    }
  };

  const handleDeleteUser = async (userId: string, username: string) => {
    if (!window.confirm(`Xóa tài khoản "${username}" và thu hồi toàn bộ phiên đăng nhập?`)) return;
    const res = await fetch(`${apiBase}/api/admin/users/${userId}`, { method: 'DELETE' });
    if (res.ok) {
      showNotice(`Đã xóa tài khoản "${username}".`);
      await fetchAllAdminData();
    } else {
      const err = await res.json().catch(() => ({}));
      alert(err.detail || 'Không thể xóa tài khoản');
    }
  };

  const handleUpdateModelFlag = async (
    modelId: string,
    patch: Partial<{ is_enabled: boolean; supports_thinking: boolean; display_name: string }>
  ) => {
    await fetch(`${apiBase}/api/admin/models/${encodeURIComponent(modelId)}`, {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    });
    await fetchAllAdminData();
    onModelsOrKeysUpdated();
  };

  const handleSaveUpstreamSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await fetch(`${apiBase}/api/admin/settings`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        upstream_url: upstreamUrl,
        default_model: defaultModel,
        temperature,
      }),
    });
    if (res.ok) {
      showNotice('Đã lưu cấu hình Upstream Proxy & Runtime thành công!');
      onModelsOrKeysUpdated();
    }
  };

  const copyKey = (id: string, val: string) => {
    navigator.clipboard.writeText(val);
    setCopiedKeyId(id);
    setTimeout(() => setCopiedKeyId(null), 1800);
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-5 bg-[#141413]/40 backdrop-blur-[2px] font-sans">
      <div
        className="relative w-full max-w-5xl bg-[#FAF9F5] border border-[#DCD4C2] rounded-2xl shadow-[0_20px_60px_rgba(20,20,19,0.22)] overflow-hidden flex flex-col h-[88vh] text-[#141413]"
        id="admin-dashboard-modal"
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 bg-[#F5F4ED] border-b border-[#E5E0D6] shrink-0">
          <div className="flex items-center gap-3">
            <div className="flex size-9 items-center justify-center rounded-xl bg-[#141413] text-[#F5F4ED]">
              <ShieldCheck className="size-5 text-[#c96442]" />
            </div>
            <div>
              <h2 className="font-serif text-lg font-medium text-[#141413] leading-tight">
                Claude Enterprise Admin Console
              </h2>
              <p className="text-xs text-[#5b5950]">
                Manage Workspace API Keys, Upstream Models (<code className="font-mono">localhost:8080/v1/models</code>), and Model Access Control
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleSyncModelsFromProxy}
              disabled={isSyncing}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#EAE4D3] hover:bg-[#DCD4C2] text-xs font-medium text-[#141413] transition cursor-pointer"
              title="Fetch live models from localhost:8080/v1/models"
            >
              <RefreshCw className={`size-3.5 text-[#c96442] ${isSyncing ? 'animate-spin' : ''}`} />
              <span>Sync Models ({models.length})</span>
            </button>
            <button
              type="button"
              onClick={onClose}
              className="p-1.5 rounded-lg text-[#5b5950] hover:text-[#141413] hover:bg-[#EAE4D3] transition cursor-pointer"
            >
              <X className="size-5" />
            </button>
          </div>
        </div>

        {/* Navigation Tabs */}
        <div className="flex items-center gap-1 px-6 py-2 bg-[#F5F4ED]/60 border-b border-[#E5E0D6] shrink-0 overflow-x-auto">
          {[
            { id: 'users', label: `Users & Accounts (${users.length})`, Icon: Users },
            { id: 'api-keys', label: `API Keys & Model Access (${apiKeys.length})`, Icon: KeyRound },
            { id: 'models', label: `Upstream Models (${models.length})`, Icon: Cpu },
            { id: 'settings', label: 'Proxy & Runtime Settings', Icon: Sliders },
            { id: 'overview', label: 'Workspace Analytics', Icon: BarChart3 },
          ].map(({ id, label, Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => setActiveTab(id as any)}
              className={`flex items-center gap-2 px-3.5 py-2 rounded-xl text-xs font-medium transition cursor-pointer whitespace-nowrap ${
                activeTab === id
                  ? 'bg-[#c96442] text-white shadow-2xs'
                  : 'text-[#5b5950] hover:bg-[#EAE4D3] hover:text-[#141413]'
              }`}
            >
              <Icon className="size-3.5" />
              <span>{label}</span>
            </button>
          ))}
        </div>

        {statusBanner && (
          <div className="px-6 py-2 bg-[#e8f2ec] border-b border-[#2c6e49]/20 text-xs font-medium text-[#2c6e49] flex items-center gap-2">
            <Check className="size-4" />
            <span>{statusBanner}</span>
          </div>
        )}

        {/* Main Body */}
        <div className="flex-1 overflow-y-auto p-6">
          {isLoading && apiKeys.length === 0 && users.length === 0 ? (
            <div className="flex items-center justify-center h-48 text-sm text-[#8a8780] gap-2">
              <Loader2 className="size-5 animate-spin text-[#c96442]" />
              <span>Loading Admin Console...</span>
            </div>
          ) : activeTab === 'users' ? (
            <div className="space-y-5">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-[#F5F4ED] p-4 rounded-2xl border border-[#E5E0D6]">
                <div>
                  <h3 className="text-sm font-medium text-[#141413]">
                    Multi-Tenant User Accounts &amp; Zero-Trust Access Governance
                  </h3>
                  <p className="text-xs text-[#5b5950]">
                    Manage registered accounts, roles, brute-force lockouts, and per-user data isolation.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setIsUserFormOpen((v) => !v)}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-xs font-medium shrink-0 transition cursor-pointer"
                >
                  <UserPlus className="size-4" />
                  <span>Create New User</span>
                </button>
              </div>

              {isUserFormOpen && (
                <form
                  onSubmit={handleCreateUser}
                  className="bg-white border-2 border-[#c96442]/40 rounded-2xl p-5 space-y-4 shadow-md"
                >
                  <div className="flex items-center justify-between border-b border-[#E5E0D6] pb-3">
                    <h4 className="font-serif text-base font-medium text-[#141413]">
                      Create New User Account
                    </h4>
                    <button
                      type="button"
                      onClick={() => setIsUserFormOpen(false)}
                      className="text-xs text-[#8a8780] hover:text-[#141413] cursor-pointer"
                    >
                      Cancel
                    </button>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
                    <div>
                      <label className="block text-xs font-medium text-[#3d3a35] mb-1">Full Name</label>
                      <input
                        type="text"
                        required
                        value={newUserFullName}
                        onChange={(e) => setNewUserFullName(e.target.value)}
                        placeholder="Nguyen Van A"
                        className="w-full px-3 py-2 rounded-xl border border-[#DCD4C2] text-xs focus:border-[#c96442] focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-[#3d3a35] mb-1">Username</label>
                      <input
                        type="text"
                        required
                        value={newUserUsername}
                        onChange={(e) => setNewUserUsername(e.target.value)}
                        placeholder="nguyenvana"
                        className="w-full px-3 py-2 rounded-xl border border-[#DCD4C2] text-xs font-mono focus:border-[#c96442] focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-[#3d3a35] mb-1">Email</label>
                      <input
                        type="email"
                        required
                        value={newUserEmail}
                        onChange={(e) => setNewUserEmail(e.target.value)}
                        placeholder="user@company.com"
                        className="w-full px-3 py-2 rounded-xl border border-[#DCD4C2] text-xs focus:border-[#c96442] focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-[#3d3a35] mb-1">Password</label>
                      <input
                        type="password"
                        required
                        minLength={8}
                        value={newUserPassword}
                        onChange={(e) => setNewUserPassword(e.target.value)}
                        placeholder="Min 8 chars (A-z, 0-9)"
                        className="w-full px-3 py-2 rounded-xl border border-[#DCD4C2] text-xs focus:border-[#c96442] focus:outline-none"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-medium text-[#3d3a35] mb-1">Role</label>
                      <select
                        value={newUserRole}
                        onChange={(e) => setNewUserRole(e.target.value as 'user' | 'admin')}
                        className="w-full px-3 py-2 rounded-xl border border-[#DCD4C2] text-xs bg-white focus:border-[#c96442] focus:outline-none"
                      >
                        <option value="user">User</option>
                        <option value="admin">Admin</option>
                      </select>
                    </div>
                  </div>

                  <div className="flex justify-end gap-2 pt-2 border-t border-[#E5E0D6]">
                    <button
                      type="button"
                      onClick={() => setIsUserFormOpen(false)}
                      className="px-4 py-2 rounded-xl border border-[#DCD4C2] text-xs font-medium text-[#5b5950] hover:bg-[#F5F4ED] cursor-pointer"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      className="px-5 py-2 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-xs font-medium cursor-pointer"
                    >
                      Create User
                    </button>
                  </div>
                </form>
              )}

              <div className="space-y-2.5">
                {users.map((u) => (
                  <div
                    key={u.id}
                    className="p-4 rounded-2xl bg-white border border-[#E5E0D6] shadow-2xs flex flex-wrap items-center justify-between gap-3"
                  >
                    <div className="space-y-1 min-w-0">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-serif text-base font-medium text-[#141413]">
                          {u.full_name || u.username}
                        </span>
                        <span className="text-xs font-mono text-[#5b5950]">@{u.username}</span>
                        <span className="text-xs text-[#8a8780]">• {u.email}</span>
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-mono uppercase ${
                            u.role === 'admin'
                              ? 'bg-[#c96442]/15 text-[#c96442] font-semibold'
                              : 'bg-[#EAE4D3] text-[#3d3a35]'
                          }`}
                        >
                          {u.role}
                        </span>
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-mono ${
                            u.is_active
                              ? 'bg-[#e8f2ec] text-[#2c6e49]'
                              : 'bg-[#b53333]/10 text-[#b53333]'
                          }`}
                        >
                          {u.is_active ? 'Active' : 'Disabled'}
                        </span>
                        {u.is_locked && (
                          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-mono bg-[#b53333]/15 text-[#b53333]">
                            <Lock className="size-3" />
                            <span>Locked ({u.failed_login_attempts} fails)</span>
                          </span>
                        )}
                      </div>
                      <div className="text-[11px] text-[#8a8780] font-mono">
                        User ID: {u.id.slice(0, 12)}… • Models: {u.allowed_models.includes('*') ? 'All (*)' : u.allowed_models.length}
                        {u.last_login_at ? ` • Last login: ${new Date(u.last_login_at).toLocaleString()}` : ''}
                      </div>
                    </div>

                    <div className="flex items-center gap-1.5">
                      {u.is_locked && (
                        <button
                          type="button"
                          onClick={() =>
                            handleUpdateUser(
                              u.id,
                              { unlock_account: true },
                              `Đã mở khóa tài khoản @${u.username}!`
                            )
                          }
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#c96442] text-white text-xs font-medium cursor-pointer"
                        >
                          <Unlock className="size-3.5" />
                          <span>Unlock</span>
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() =>
                          handleUpdateUser(
                            u.id,
                            { role: u.role === 'admin' ? 'user' : 'admin' },
                            `Đã đổi quyền @${u.username} thành ${u.role === 'admin' ? 'user' : 'admin'}`
                          )
                        }
                        className="px-2.5 py-1 rounded-lg bg-[#F5F4ED] hover:bg-[#EAE4D3] text-xs text-[#141413] border border-[#E5E0D6] cursor-pointer"
                      >
                        Make {u.role === 'admin' ? 'User' : 'Admin'}
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          handleUpdateUser(
                            u.id,
                            { is_active: !u.is_active },
                            `${u.is_active ? 'Đã khóa' : 'Đã kích hoạt'} tài khoản @${u.username}`
                          )
                        }
                        className="px-2.5 py-1 rounded-lg bg-[#F5F4ED] hover:bg-[#EAE4D3] text-xs text-[#5b5950] border border-[#E5E0D6] cursor-pointer"
                      >
                        {u.is_active ? 'Disable' : 'Enable'}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteUser(u.id, u.username)}
                        className="p-1.5 rounded-lg text-[#8a8780] hover:text-[#b53333] hover:bg-[#b53333]/10 transition cursor-pointer"
                        title="Delete User"
                      >
                        <Trash2 className="size-4" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ) : activeTab === 'api-keys' ? (
            <div className="space-y-5">
              {/* Top Action Bar */}
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-[#F5F4ED] p-4 rounded-2xl border border-[#E5E0D6]">
                <div>
                  <h3 className="text-sm font-medium text-[#141413]">
                    API Keys &amp; Per-Key Model Entitlements
                  </h3>
                  <p className="text-xs text-[#5b5950]">
                    Assign specific models from <code className="font-mono">localhost:8080/v1/models</code> to each API key. Users logging in with an API key will only see and use the models you authorize.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={openCreateKeyForm}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-xs font-medium shrink-0 transition cursor-pointer"
                  id="admin-create-apikey-btn"
                >
                  <Plus className="size-4" />
                  <span>Create New API Key</span>
                </button>
              </div>

              {/* Create / Edit Key Form Drawer */}
              {isKeyFormOpen && (
                <form
                  onSubmit={handleSaveApiKey}
                  className="bg-white border-2 border-[#c96442]/40 rounded-2xl p-5 space-y-4 shadow-md"
                >
                  <div className="flex items-center justify-between border-b border-[#E5E0D6] pb-3">
                    <h4 className="font-serif text-base font-medium text-[#141413]">
                      {editingKeyId ? 'Edit API Key & Model Permissions' : 'Create New Workspace API Key'}
                    </h4>
                    <button
                      type="button"
                      onClick={() => setIsKeyFormOpen(false)}
                      className="text-xs text-[#8a8780] hover:text-[#141413] cursor-pointer"
                    >
                      Cancel
                    </button>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
                    <div>
                      <label className="block text-xs font-medium text-[#3d3a35] mb-1">
                        Key Label / Owner Name
                      </label>
                      <input
                        type="text"
                        required
                        value={keyName}
                        onChange={(e) => setKeyName(e.target.value)}
                        placeholder="e.g., Developer Team Key"
                        className="w-full px-3 py-2 rounded-xl border border-[#DCD4C2] text-xs focus:border-[#c96442] focus:outline-none"
                      />
                    </div>

                    <div>
                      <label className="block text-xs font-medium text-[#3d3a35] mb-1">
                        Role
                      </label>
                      <select
                        value={keyRole}
                        onChange={(e) => setKeyRole(e.target.value as 'user' | 'admin')}
                        className="w-full px-3 py-2 rounded-xl border border-[#DCD4C2] text-xs bg-white focus:border-[#c96442] focus:outline-none"
                      >
                        <option value="user">User (Restricted to selected models)</option>
                        <option value="admin">Admin (Full Console &amp; Model Access)</option>
                      </select>
                    </div>

                    <div>
                      <label className="block text-xs font-medium text-[#3d3a35] mb-1">
                        Custom Key String (Optional)
                      </label>
                      <input
                        type="text"
                        disabled={Boolean(editingKeyId)}
                        value={customKeyValue}
                        onChange={(e) => setCustomKeyValue(e.target.value)}
                        placeholder="Leave blank to auto-generate sk-claude-..."
                        className="w-full px-3 py-2 rounded-xl border border-[#DCD4C2] text-xs font-mono disabled:bg-[#F5F4ED] focus:border-[#c96442] focus:outline-none"
                      />
                    </div>
                  </div>

                  {/* Model Entitlement Matrix */}
                  <div className="space-y-2.5 pt-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <label className="text-xs font-medium text-[#141413]">
                        Authorized Models from <code className="font-mono">localhost:8080/v1/models</code>:
                      </label>
                      <div className="flex items-center gap-3 text-xs">
                        <label className="inline-flex items-center gap-1.5 cursor-pointer font-medium text-[#c96442]">
                          <input
                            type="checkbox"
                            checked={grantAllModels}
                            onChange={(e) => setGrantAllModels(e.target.checked)}
                            className="accent-[#c96442]"
                          />
                          <span>Allow All Models (*)</span>
                        </label>
                        {!grantAllModels && (
                          <>
                            <button
                              type="button"
                              onClick={() => setSelectedModelIds(models.map((m) => m.id))}
                              className="text-[#5b5950] hover:text-[#141413] underline cursor-pointer"
                            >
                              Select all {models.length}
                            </button>
                            <button
                              type="button"
                              onClick={() => setSelectedModelIds([])}
                              className="text-[#5b5950] hover:text-[#141413] underline cursor-pointer"
                            >
                              Clear
                            </button>
                          </>
                        )}
                      </div>
                    </div>

                    {!grantAllModels && (
                      <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2 max-h-60 overflow-y-auto p-3 rounded-xl bg-[#F5F4ED] border border-[#E5E0D6]">
                        {models.map((m) => {
                          const checked = selectedModelIds.includes(m.id);
                          return (
                            <div
                              key={m.id}
                              onClick={() => toggleModelSelectionForKey(m.id)}
                              className={`flex items-start gap-2 p-2 rounded-lg border text-xs cursor-pointer transition ${
                                checked
                                  ? 'bg-white border-[#c96442] text-[#141413] shadow-2xs'
                                  : 'bg-transparent border-transparent hover:bg-white/60 text-[#5b5950]'
                              }`}
                            >
                              {checked ? (
                                <CheckSquare className="size-4 text-[#c96442] shrink-0 mt-0.5" />
                              ) : (
                                <SquareIcon className="size-4 text-[#8a8780] shrink-0 mt-0.5" />
                              )}
                              <div className="min-w-0 flex-1">
                                <div className="font-medium truncate">{m.display_name || m.name}</div>
                                <div className="text-[10px] font-mono text-[#8a8780] truncate">{m.id}</div>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}

                    {/* Default Model Selector */}
                    <div className="flex items-center gap-3 pt-1">
                      <span className="text-xs font-medium text-[#3d3a35]">Default Model for this Key:</span>
                      <select
                        value={keyDefaultModel}
                        onChange={(e) => setKeyDefaultModel(e.target.value)}
                        className="px-3 py-1.5 rounded-xl border border-[#DCD4C2] text-xs bg-white font-mono"
                      >
                        {(grantAllModels
                          ? models
                          : models.filter((m) => selectedModelIds.includes(m.id))
                        ).map((m) => (
                          <option key={m.id} value={m.id}>
                            {m.display_name || m.name} ({m.id})
                          </option>
                        ))}
                      </select>
                    </div>
                  </div>

                  <div className="flex justify-end gap-2 pt-2 border-t border-[#E5E0D6]">
                    <button
                      type="button"
                      onClick={() => setIsKeyFormOpen(false)}
                      className="px-4 py-2 rounded-xl border border-[#DCD4C2] text-xs font-medium text-[#5b5950] hover:bg-[#F5F4ED] cursor-pointer"
                    >
                      Cancel
                    </button>
                    <button
                      type="submit"
                      className="px-5 py-2 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-xs font-medium cursor-pointer"
                    >
                      {editingKeyId ? 'Save Changes' : 'Create API Key'}
                    </button>
                  </div>
                </form>
              )}

              {/* API Keys List */}
              <div className="space-y-3">
                {apiKeys.map((item) => (
                  <div
                    key={item.id}
                    className="p-4 rounded-2xl bg-white border border-[#E5E0D6] shadow-2xs flex flex-col gap-3"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2.5">
                        <span className="font-serif text-base font-medium text-[#141413]">
                          {item.name}
                        </span>
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-mono uppercase ${
                            item.role === 'admin'
                              ? 'bg-[#c96442]/15 text-[#c96442] font-semibold'
                              : 'bg-[#EAE4D3] text-[#3d3a35]'
                          }`}
                        >
                          {item.role}
                        </span>
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-mono ${
                            item.is_active
                              ? 'bg-[#e8f2ec] text-[#2c6e49]'
                              : 'bg-[#b53333]/10 text-[#b53333]'
                          }`}
                        >
                          {item.is_active ? 'Active' : 'Revoked'}
                        </span>
                      </div>

                      <div className="flex items-center gap-1.5">
                        {onSwitchActiveApiKey && item.is_active && (
                          <button
                            type="button"
                            onClick={() => {
                              onSwitchActiveApiKey(item.key_value);
                              onClose();
                            }}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#F5F4ED] hover:bg-[#c96442] hover:text-white text-[#3d3a35] border border-[#DCD4C2] text-xs font-medium transition cursor-pointer"
                            title="Test and use this API Key in Chat immediately"
                          >
                            <LogIn className="size-3.5" />
                            <span>Use this Key</span>
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => openEditKeyForm(item)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-[#F5F4ED] hover:bg-[#EAE4D3] text-[#141413] border border-[#E5E0D6] text-xs font-medium transition cursor-pointer"
                        >
                          <Edit3 className="size-3.5 text-[#c96442]" />
                          <span>Configure Models</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => handleToggleKeyActive(item)}
                          className="px-2.5 py-1 rounded-lg bg-[#F5F4ED] hover:bg-[#EAE4D3] text-xs text-[#5b5950] border border-[#E5E0D6] cursor-pointer"
                        >
                          {item.is_active ? 'Disable' : 'Enable'}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteKey(item.id)}
                          className="p-1.5 rounded-lg text-[#8a8780] hover:text-[#b53333] hover:bg-[#b53333]/10 transition cursor-pointer"
                          title="Delete API Key"
                        >
                          <Trash2 className="size-4" />
                        </button>
                      </div>
                    </div>

                    {/* Key String + Usage */}
                    <div className="flex flex-wrap items-center justify-between gap-2 bg-[#F5F4ED] px-3 py-2 rounded-xl border border-[#E5E0D6]">
                      <div className="flex items-center gap-2 min-w-0">
                        <code className="font-mono text-xs text-[#141413] truncate">
                          {item.key_value}
                        </code>
                        <button
                          type="button"
                          onClick={() => copyKey(item.id, item.key_value)}
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-white hover:bg-[#EAE4D3] border border-[#DCD4C2] text-[11px] text-[#3d3a35] cursor-pointer"
                        >
                          {copiedKeyId === item.id ? (
                            <>
                              <Check className="size-3 text-[#2c6e49]" />
                              <span>Copied</span>
                            </>
                          ) : (
                            <>
                              <Copy className="size-3" />
                              <span>Copy</span>
                            </>
                          )}
                        </button>
                      </div>
                      <div className="text-[11px] text-[#8a8780] font-mono">
                        Default: <strong className="text-[#3d3a35]">{item.default_model || 'auto'}</strong> • Requests: {item.usage_count || 0}
                      </div>
                    </div>

                    {/* Authorized Models Chips */}
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="text-[11px] font-medium text-[#5b5950] mr-1">
                        Allowed Models:
                      </span>
                      {item.allowed_models.includes('*') ? (
                        <span className="px-2.5 py-0.5 rounded-md bg-[#c96442]/12 text-[#c96442] text-xs font-medium">
                          All Upstream Models ({models.length})
                        </span>
                      ) : (
                        item.allowed_models.map((mid) => (
                          <span
                            key={mid}
                            className="px-2 py-0.5 rounded-md bg-[#EAE4D3]/75 text-[#141413] font-mono text-[11px] border border-[#DCD4C2]"
                          >
                            {mid}
                          </span>
                        ))
                      )}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ) : activeTab === 'models' ? (
            <div className="space-y-4">
              <div className="flex items-center justify-between bg-[#F5F4ED] p-4 rounded-2xl border border-[#E5E0D6]">
                <div>
                  <h3 className="text-sm font-medium text-[#141413]">
                    Upstream Models Catalog (<code className="font-mono">{upstreamUrl}/v1/models</code>)
                  </h3>
                  <p className="text-xs text-[#5b5950]">
                    Enable/disable models globally or toggle Extended Thinking &amp; Vision capabilities.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={handleSyncModelsFromProxy}
                  disabled={isSyncing}
                  className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-xs font-medium cursor-pointer"
                >
                  <RefreshCw className={`size-3.5 ${isSyncing ? 'animate-spin' : ''}`} />
                  <span>Sync from localhost:8080</span>
                </button>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {models.map((m) => (
                  <div
                    key={m.id}
                    className={`p-3.5 rounded-2xl border transition flex items-start justify-between gap-3 ${
                      m.is_enabled !== false
                        ? 'bg-white border-[#E5E0D6]'
                        : 'bg-[#F5F4ED]/60 border-[#E5E0D6] opacity-60'
                    }`}
                  >
                    <div className="min-w-0 flex-1 space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="font-serif font-medium text-sm text-[#141413] truncate">
                          {m.display_name || m.name}
                        </span>
                        <span className="px-1.5 py-0.2 rounded bg-[#EAE4D3] text-[10px] font-mono text-[#5b5950]">
                          {m.owned_by || 'anthropic'}
                        </span>
                      </div>
                      <div className="text-xs font-mono text-[#c96442]">{m.id}</div>
                      {m.description && (
                        <div className="text-[11px] text-[#8a8780] truncate">{m.description}</div>
                      )}
                    </div>

                    <div className="flex items-center gap-1.5 shrink-0">
                      <button
                        type="button"
                        onClick={() =>
                          handleUpdateModelFlag(m.id, {
                            supports_thinking: !m.supports_thinking,
                          })
                        }
                        title="Toggle Extended Thinking support"
                        className={`px-2 py-1 rounded-lg text-[11px] font-medium flex items-center gap-1 border cursor-pointer ${
                          m.supports_thinking
                            ? 'bg-[#c96442]/12 text-[#c96442] border-[#c96442]/30'
                            : 'bg-[#F5F4ED] text-[#8a8780] border-[#E5E0D6]'
                        }`}
                      >
                        <Brain className="size-3" />
                        <span>Thinking</span>
                      </button>

                      <button
                        type="button"
                        onClick={() =>
                          handleUpdateModelFlag(m.id, {
                            is_enabled: m.is_enabled === false,
                          })
                        }
                        className={`px-2.5 py-1 rounded-lg text-[11px] font-medium border cursor-pointer ${
                          m.is_enabled !== false
                            ? 'bg-[#e8f2ec] text-[#2c6e49] border-[#2c6e49]/20'
                            : 'bg-[#F5F4ED] text-[#8a8780] border-[#DCD4C2]'
                        }`}
                      >
                        {m.is_enabled !== false ? 'Enabled' : 'Disabled'}
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          ) : activeTab === 'settings' ? (
            <form onSubmit={handleSaveUpstreamSettings} className="max-w-xl space-y-5 bg-white p-6 rounded-2xl border border-[#E5E0D6]">
              <h3 className="font-serif text-base font-medium text-[#141413]">
                Upstream LLM Proxy &amp; Global Runtime Settings
              </h3>

              <div className="space-y-1.5">
                <label className="block text-xs font-medium text-[#3d3a35]">
                  Upstream Proxy Base URL
                </label>
                <input
                  type="text"
                  value={upstreamUrl}
                  onChange={(e) => setUpstreamUrl(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-[#DCD4C2] text-sm font-mono focus:border-[#c96442] focus:outline-none"
                />
                <p className="text-[11px] text-[#8a8780]">
                  Models are discovered from <code className="font-mono">{upstreamUrl}/v1/models</code>.
                </p>
              </div>

              <div className="space-y-1.5">
                <label className="block text-xs font-medium text-[#3d3a35]">
                  Global Default Model
                </label>
                <select
                  value={defaultModel}
                  onChange={(e) => setDefaultModel(e.target.value)}
                  className="w-full px-3.5 py-2.5 rounded-xl border border-[#DCD4C2] text-sm bg-white font-mono focus:border-[#c96442] focus:outline-none"
                >
                  {models.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.display_name || m.name} ({m.id})
                    </option>
                  ))}
                </select>
              </div>

              <div className="space-y-1.5">
                <label className="block text-xs font-medium text-[#3d3a35]">
                  Default Sampling Temperature: {temperature.toFixed(1)}
                </label>
                <input
                  type="range"
                  min="0"
                  max="1.5"
                  step="0.1"
                  value={temperature}
                  onChange={(e) => setTemperature(parseFloat(e.target.value))}
                  className="w-full accent-[#c96442]"
                />
              </div>

              <button
                type="submit"
                className="px-5 py-2.5 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-xs font-medium cursor-pointer"
              >
                Save Upstream Settings
              </button>
            </form>
          ) : (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
              {[
                { label: 'Active API Keys', value: `${overview?.active_keys ?? apiKeys.length} / ${overview?.total_keys ?? apiKeys.length}` },
                { label: 'Upstream Models', value: `${overview?.enabled_models ?? models.length} / ${overview?.total_models ?? models.length}` },
                { label: 'Total Chat Requests', value: overview?.total_requests ?? 0 },
                { label: 'Indexed UUIDv7 Files', value: overview?.indexed_files ?? 0 },
                { label: 'Saved User Memories', value: overview?.memories_count ?? 0 },
                { label: 'Daily Tasks', value: overview?.tasks_count ?? 0 },
                { label: 'Claude Projects', value: overview?.projects_count ?? 0 },
                { label: 'Custom Skills', value: overview?.custom_skills_count ?? 0 },
              ].map((stat) => (
                <div
                  key={stat.label}
                  className="p-4 rounded-2xl bg-white border border-[#E5E0D6] shadow-2xs space-y-1"
                >
                  <div className="text-xs text-[#8a8780]">{stat.label}</div>
                  <div className="font-serif text-2xl font-medium text-[#141413]">{stat.value}</div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
