/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState } from 'react';
import { Lock, Trash2, Unlock, UserPlus } from 'lucide-react';
import { UserAdminItem } from '../../types';
import { createAdminUser, deleteAdminUser, updateAdminUser } from '../../api';

interface AdminUsersTabProps {
  apiBase: string;
  users: UserAdminItem[];
  onRefresh: () => Promise<void>;
  onModelsOrKeysUpdated: () => void;
  showNotice: (msg: string) => void;
}

export const AdminUsersTab: React.FC<AdminUsersTabProps> = ({
  apiBase,
  users,
  onRefresh,
  onModelsOrKeysUpdated,
  showNotice,
}) => {
  const [isUserFormOpen, setIsUserFormOpen] = useState(false);
  const [newUserUsername, setNewUserUsername] = useState('');
  const [newUserEmail, setNewUserEmail] = useState('');
  const [newUserFullName, setNewUserFullName] = useState('');
  const [newUserPassword, setNewUserPassword] = useState('');
  const [newUserRole, setNewUserRole] = useState<'user' | 'admin'>('user');

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await createAdminUser(apiBase, {
        username: newUserUsername.trim(),
        email: newUserEmail.trim(),
        full_name: newUserFullName.trim(),
        password: newUserPassword,
        role: newUserRole,
        allowed_models: ['*'],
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
      await onRefresh();
    } catch (e) {
      console.error('Failed creating user:', e);
    }
  };

  const handleUpdateUser = async (
    userId: string,
    patch: Record<string, any>,
    notice?: string
  ) => {
    const res = await updateAdminUser(apiBase, userId, patch);
    if (res.ok) {
      if (notice) showNotice(notice);
      await onRefresh();
      onModelsOrKeysUpdated();
    } else {
      const err = await res.json().catch(() => ({}));
      alert(err.detail || 'Cập nhật thất bại');
    }
  };

  const handleDeleteUser = async (userId: string, username: string) => {
    if (!window.confirm(`Xóa tài khoản "${username}" và thu hồi toàn bộ phiên đăng nhập?`))
      return;
    const res = await deleteAdminUser(apiBase, userId);
    if (res.ok) {
      showNotice(`Đã xóa tài khoản "${username}".`);
      await onRefresh();
    } else {
      const err = await res.json().catch(() => ({}));
      alert(err.detail || 'Không thể xóa tài khoản');
    }
  };

  return (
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
                User ID: {u.id.slice(0, 12)}… • Models:{' '}
                {u.allowed_models.includes('*') ? 'All (*)' : u.allowed_models.length}
                {u.last_login_at
                  ? ` • Last login: ${new Date(u.last_login_at).toLocaleString()}`
                  : ''}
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
  );
};
