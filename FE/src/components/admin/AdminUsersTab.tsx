/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState } from 'react';
import {
  Check,
  CheckSquare,
  Edit3,
  Lock,
  Plus,
  Shield,
  SlidersHorizontal,
  Sparkles,
  Square as SquareIcon,
  Trash2,
  Unlock,
  UserPlus,
  Users,
  Wrench,
  Bot,
  Key,
  Eye,
  EyeOff,
  Copy,
  Server,
} from 'lucide-react';
import { UpstreamModelItem, UserAdminItem } from '../../types';
import { createAdminUser, deleteAdminUser, updateAdminUser, fetchAdminUserApiKey } from '../../api';

interface AdminUsersTabProps {
  apiBase: string;
  users: UserAdminItem[];
  models: UpstreamModelItem[];
  tools?: any[];
  skills?: any[];
  onRefresh: () => Promise<void>;
  onModelsOrKeysUpdated: () => void;
  showNotice: (msg: string) => void;
}

export const AdminUsersTab: React.FC<AdminUsersTabProps> = ({
  apiBase,
  users,
  models,
  tools = [],
  skills = [],
  onRefresh,
  onModelsOrKeysUpdated,
  showNotice,
}) => {
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [editingUserId, setEditingUserId] = useState<string | null>(null);

  // Form Fields
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [fullName, setFullName] = useState('');
  const [password, setPassword] = useState('');
  const [role, setRole] = useState<'user' | 'admin'>('user');
  const [defaultModel, setDefaultModel] = useState('claude-sonnet-4-6');

  // Models Scoping
  const [grantAllModels, setGrantAllModels] = useState(true);
  const [selectedModelIds, setSelectedModelIds] = useState<string[]>([]);

  // Tools Scoping (Stored by tool_id in DB)
  const [grantAllTools, setGrantAllTools] = useState(true);
  const [selectedToolIds, setSelectedToolIds] = useState<string[]>([]);

  // Skills Scoping
  const [grantAllSkills, setGrantAllSkills] = useState(true);
  const [selectedSkillIds, setSelectedSkillIds] = useState<string[]>([]);

  // LLM Key Monitoring
  const [revealedKeys, setRevealedKeys] = useState<Record<string, string>>({});
  const [copiedUserId, setCopiedUserId] = useState<string | null>(null);
  const [loadingKeyUserId, setLoadingKeyUserId] = useState<string | null>(null);

  const openCreateForm = () => {
    setEditingUserId(null);
    setUsername('');
    setEmail('');
    setFullName('');
    setPassword('');
    setRole('user');
    setDefaultModel(models[0]?.id || 'claude-sonnet-4-6');

    setGrantAllModels(true);
    setSelectedModelIds(models.map((m) => m.id));

    setGrantAllTools(true);
    setSelectedToolIds(tools.map((t) => t.id || t.name));

    setGrantAllSkills(true);
    setSelectedSkillIds(skills.map((s) => s.id || s.slug));

    setIsFormOpen(true);
  };

  const openEditForm = (u: UserAdminItem) => {
    setEditingUserId(u.id);
    setUsername(u.username);
    setEmail(u.email);
    setFullName(u.full_name);
    setPassword('');
    setRole(u.role);
    setDefaultModel(u.default_model || models[0]?.id || 'claude-sonnet-4-6');

    // Models
    const isAllModels = (u.allowed_models || []).includes('*');
    setGrantAllModels(isAllModels);
    setSelectedModelIds(isAllModels ? models.map((m) => m.id) : [...(u.allowed_models || [])]);

    // Tools
    const isAllTools = (u.allowed_tools || []).includes('*');
    setGrantAllTools(isAllTools);
    setSelectedToolIds(isAllTools ? tools.map((t) => t.id || t.name) : [...(u.allowed_tools || [])]);

    // Skills
    const isAllSkills = (u.allowed_skills || []).includes('*');
    setGrantAllSkills(isAllSkills);
    setSelectedSkillIds(isAllSkills ? skills.map((s) => s.id || s.slug) : [...(u.allowed_skills || [])]);

    setIsFormOpen(true);
  };

  const handleSaveUser = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !email.trim()) return;

    const allowedModels = grantAllModels ? ['*'] : selectedModelIds;
    const allowedTools = grantAllTools ? ['*'] : selectedToolIds;
    const allowedSkills = grantAllSkills ? ['*'] : selectedSkillIds;

    try {
      if (editingUserId) {
        const patch: Record<string, any> = {
          full_name: fullName.trim(),
          email: email.trim(),
          role,
          allowed_models: allowedModels,
          default_model: defaultModel,
          allowed_tools: allowedTools,
          allowed_skills: allowedSkills,
        };
        if (password.trim()) {
          patch.new_password = password.trim();
        }
        const res = await updateAdminUser(apiBase, editingUserId, patch);
        if (res.ok) {
          showNotice(`Đã cập nhật phân quyền cho người dùng @${username}!`);
        } else {
          const err = await res.json().catch(() => ({}));
          alert(err.detail || 'Cập nhật tài khoản thất bại.');
          return;
        }
      } else {
        if (!password.trim()) {
          alert('Vui lòng nhập mật khẩu cho tài khoản mới.');
          return;
        }
        const res = await createAdminUser(apiBase, {
          username: username.trim(),
          email: email.trim(),
          full_name: fullName.trim(),
          password: password.trim(),
          role,
          allowed_models: allowedModels,
          allowed_tools: allowedTools,
          allowed_skills: allowedSkills,
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          alert(err.detail || 'Không thể tạo tài khoản người dùng.');
          return;
        }
        showNotice(`Đã tạo người dùng @${username} thành công!`);
      }

      setIsFormOpen(false);
      await onRefresh();
      onModelsOrKeysUpdated();
    } catch (e: any) {
      console.error('Failed saving user:', e);
      alert('Lỗi kết nối khi lưu tài khoản.');
    }
  };

  const handleToggleLock = async (u: UserAdminItem) => {
    if (u.is_locked) {
      await updateAdminUser(apiBase, u.id, { unlock_account: true });
      showNotice(`Đã mở khóa tài khoản @${u.username}!`);
    } else {
      await updateAdminUser(apiBase, u.id, { is_active: !u.is_active });
      showNotice(`${u.is_active ? 'Đã vô hiệu hóa' : 'Đã kích hoạt'} tài khoản @${u.username}.`);
    }
    await onRefresh();
    onModelsOrKeysUpdated();
  };

  const handleDeleteUser = async (userId: string, uname: string) => {
    if (!window.confirm(`Bạn có chắc chắn muốn xóa tài khoản "${uname}" và thu hồi toàn bộ quyền truy cập?`)) {
      return;
    }
    const res = await deleteAdminUser(apiBase, userId);
    if (res.ok) {
      showNotice(`Đã xóa tài khoản @${uname}.`);
      await onRefresh();
    } else {
      const err = await res.json().catch(() => ({}));
      alert(err.detail || 'Không thể xóa tài khoản');
    }
  };

  const handleToggleRevealKey = async (userId: string) => {
    if (revealedKeys[userId]) {
      setRevealedKeys((prev) => {
        const next = { ...prev };
        delete next[userId];
        return next;
      });
      return;
    }
    setLoadingKeyUserId(userId);
    try {
      const data = await fetchAdminUserApiKey(apiBase, userId);
      setRevealedKeys((prev) => ({ ...prev, [userId]: data?.api_key || '(Trống)' }));
    } catch (err: any) {
      alert(err.message || 'Không thể lấy API key');
    } finally {
      setLoadingKeyUserId(null);
    }
  };

  const handleCopyUserKey = async (userId: string) => {
    try {
      let keyToCopy = revealedKeys[userId];
      if (!keyToCopy) {
        const data = await fetchAdminUserApiKey(apiBase, userId);
        keyToCopy = data?.api_key;
      }
      if (keyToCopy && keyToCopy !== '(Trống)') {
        await navigator.clipboard.writeText(keyToCopy);
        setCopiedUserId(userId);
        setTimeout(() => setCopiedUserId(null), 2000);
        showNotice('Đã copy API Key vào clipboard!');
      } else {
        alert('Người dùng chưa có API Key.');
      }
    } catch (err: any) {
      alert('Không thể copy API key');
    }
  };

  // Group tools by category
  const toolCategories = Array.from(new Set(tools.map((t) => t.category || 'utilities')));

  return (
    <div className="space-y-5 text-[#141413]">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-[#F5F4ED] p-4 rounded-2xl border border-[#E5E0D6]">
        <div>
          <h3 className="text-sm font-medium text-[#141413] flex items-center gap-2">
            <Users className="size-4 text-[#c96442]" />
            <span>Quản lý Tài khoản &amp; Phân quyền RBAC (Tools &amp; Skills)</span>
          </h3>
          <p className="text-xs text-[#5b5950]">
            Gán quyền sử dụng Models, Tools và Skills chi tiết cho từng người dùng. User chỉ thấy các tính năng được cấp phép.
          </p>
        </div>
        <button
          type="button"
          onClick={openCreateForm}
          className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-xs font-medium shrink-0 transition cursor-pointer"
        >
          <UserPlus className="size-4" />
          <span>Tạo người dùng mới</span>
        </button>
      </div>

      {/* CREATE / EDIT USER MODAL FORM */}
      {isFormOpen && (
        <form
          onSubmit={handleSaveUser}
          className="bg-white border-2 border-[#c96442]/40 rounded-2xl p-5 sm:p-6 space-y-5 shadow-lg max-h-[80vh] overflow-y-auto"
        >
          <div className="flex items-center justify-between border-b border-[#E5E0D6] pb-3">
            <h4 className="font-serif text-base font-medium text-[#141413]">
              {editingUserId ? `Chỉnh sửa phân quyền: @${username}` : 'Tạo tài khoản người dùng mới'}
            </h4>
            <button
              type="button"
              onClick={() => setIsFormOpen(false)}
              className="text-xs text-[#8a8780] hover:text-[#141413] cursor-pointer"
            >
              Hủy bỏ
            </button>
          </div>

          {/* Basic User Information */}
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-4 gap-3.5">
            <div>
              <label className="block text-xs font-semibold text-[#3d3a35] mb-1">Username</label>
              <input
                type="text"
                required
                disabled={Boolean(editingUserId)}
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="vd: john_doe"
                className="w-full px-3 py-2 rounded-xl border border-[#DCD4C2] text-xs disabled:bg-[#F5F4ED] font-mono focus:border-[#c96442] focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#3d3a35] mb-1">Email</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="user@example.com"
                className="w-full px-3 py-2 rounded-xl border border-[#DCD4C2] text-xs focus:border-[#c96442] focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#3d3a35] mb-1">Họ và tên</label>
              <input
                type="text"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="vd: John Doe"
                className="w-full px-3 py-2 rounded-xl border border-[#DCD4C2] text-xs focus:border-[#c96442] focus:outline-none"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-[#3d3a35] mb-1">Vai trò (Role)</label>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as 'user' | 'admin')}
                className="w-full px-3 py-2 rounded-xl border border-[#DCD4C2] text-xs bg-white focus:border-[#c96442] focus:outline-none"
              >
                <option value="user">User (Người dùng theo phân quyền)</option>
                <option value="admin">Admin (Toàn quyền quản trị &amp; hệ thống)</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-[#3d3a35] mb-1">
              {editingUserId ? 'Đổi mật khẩu mới (để trống nếu giữ nguyên)' : 'Mật khẩu khởi tạo'}
            </label>
            <input
              type="password"
              required={!editingUserId}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder={editingUserId ? 'Nhập mật khẩu mới nếu muốn đổi' : 'Ít nhất 8 ký tự'}
              className="w-full max-w-md px-3 py-2 rounded-xl border border-[#DCD4C2] text-xs focus:border-[#c96442] focus:outline-none"
            />
          </div>

          {/* SECTION 1: ASSIGN TOOLS (STORED BY TOOL_ID) */}
          <div className="space-y-2 pt-2 border-t border-[#E5E0D6]">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label className="text-xs font-semibold text-[#141413] flex items-center gap-1.5">
                <Wrench className="size-3.5 text-[#c96442]" />
                <span>Phân quyền Tools ({grantAllTools ? 'Tất cả (*)' : `${selectedToolIds.length}/${tools.length}`}):</span>
              </label>

              <div className="flex items-center gap-3 text-xs">
                <label className="inline-flex items-center gap-1.5 cursor-pointer font-medium text-[#c96442]">
                  <input
                    type="checkbox"
                    checked={grantAllTools}
                    onChange={(e) => setGrantAllTools(e.target.checked)}
                    className="accent-[#c96442]"
                  />
                  <span>Cho phép tất cả Tools (*)</span>
                </label>
                {!grantAllTools && (
                  <>
                    <button
                      type="button"
                      onClick={() => setSelectedToolIds(tools.map((t) => t.id || t.name))}
                      className="text-[#5b5950] hover:text-[#141413] underline cursor-pointer"
                    >
                      Chọn tất cả ({tools.length})
                    </button>
                    <button
                      type="button"
                      onClick={() => setSelectedToolIds([])}
                      className="text-[#5b5950] hover:text-[#141413] underline cursor-pointer"
                    >
                      Bỏ chọn
                    </button>
                  </>
                )}
              </div>
            </div>

            {!grantAllTools && (
              <div className="p-3.5 rounded-xl bg-[#FAF9F5] border border-[#E5E0D6] max-h-56 overflow-y-auto space-y-3">
                {toolCategories.map((cat) => {
                  const catTools = tools.filter((t) => (t.category || 'utilities') === cat);
                  const catLabel = catTools[0]?.category_label || cat;
                  return (
                    <div key={cat} className="space-y-1.5">
                      <div className="text-[11px] font-semibold text-[#8a8780] uppercase tracking-wider">
                        {catLabel}
                      </div>
                      <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2">
                        {catTools.map((t) => {
                          const tid = t.id || t.name;
                          const checked = selectedToolIds.includes(tid);
                          return (
                            <div
                              key={tid}
                              onClick={() => {
                                setSelectedToolIds((prev) =>
                                  prev.includes(tid) ? prev.filter((id) => id !== tid) : [...prev, tid]
                                );
                              }}
                              className={`flex items-start gap-2 p-2 rounded-lg border text-xs cursor-pointer transition ${
                                checked
                                  ? 'bg-white border-[#c96442] text-[#141413] shadow-xs'
                                  : 'bg-transparent border-transparent hover:bg-white/60 text-[#5b5950]'
                              }`}
                            >
                              {checked ? (
                                <CheckSquare className="size-3.5 text-[#c96442] shrink-0 mt-0.5" />
                              ) : (
                                <SquareIcon className="size-3.5 text-[#8a8780] shrink-0 mt-0.5" />
                              )}
                              <div className="min-w-0 flex-1">
                                <div className="font-medium truncate">{t.label || t.name}</div>
                                <div className="text-[10px] font-mono text-[#8a8780] truncate">{tid}</div>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* SECTION 2: ASSIGN SKILLS */}
          <div className="space-y-2 pt-2 border-t border-[#E5E0D6]">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label className="text-xs font-semibold text-[#141413] flex items-center gap-1.5">
                <Sparkles className="size-3.5 text-[#c96442]" />
                <span>Phân quyền Skills ({grantAllSkills ? 'Tất cả (*)' : `${selectedSkillIds.length}/${skills.length}`}):</span>
              </label>

              <div className="flex items-center gap-3 text-xs">
                <label className="inline-flex items-center gap-1.5 cursor-pointer font-medium text-[#c96442]">
                  <input
                    type="checkbox"
                    checked={grantAllSkills}
                    onChange={(e) => setGrantAllSkills(e.target.checked)}
                    className="accent-[#c96442]"
                  />
                  <span>Cho phép tất cả Skills (*)</span>
                </label>
                {!grantAllSkills && (
                  <>
                    <button
                      type="button"
                      onClick={() => setSelectedSkillIds(skills.map((s) => s.id || s.slug))}
                      className="text-[#5b5950] hover:text-[#141413] underline cursor-pointer"
                    >
                      Chọn tất cả ({skills.length})
                    </button>
                    <button
                      type="button"
                      onClick={() => setSelectedSkillIds([])}
                      className="text-[#5b5950] hover:text-[#141413] underline cursor-pointer"
                    >
                      Bỏ chọn
                    </button>
                  </>
                )}
              </div>
            </div>

            {!grantAllSkills && (
              <div className="p-3.5 rounded-xl bg-[#FAF9F5] border border-[#E5E0D6] max-h-48 overflow-y-auto">
                <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2">
                  {skills.map((s) => {
                    const sid = s.id || s.slug;
                    const checked = selectedSkillIds.includes(sid) || selectedSkillIds.includes(s.slug);
                    return (
                      <div
                        key={sid}
                        onClick={() => {
                          setSelectedSkillIds((prev) =>
                            prev.includes(sid) ? prev.filter((id) => id !== sid && id !== s.slug) : [...prev, sid]
                          );
                        }}
                        className={`flex items-start gap-2 p-2 rounded-lg border text-xs cursor-pointer transition ${
                          checked
                            ? 'bg-white border-[#c96442] text-[#141413] shadow-xs'
                            : 'bg-transparent border-transparent hover:bg-white/60 text-[#5b5950]'
                        }`}
                      >
                        {checked ? (
                          <CheckSquare className="size-3.5 text-[#c96442] shrink-0 mt-0.5" />
                        ) : (
                          <SquareIcon className="size-3.5 text-[#8a8780] shrink-0 mt-0.5" />
                        )}
                        <div className="min-w-0 flex-1">
                          <div className="font-medium truncate">{s.name}</div>
                          <div className="text-[10px] font-mono text-[#8a8780] truncate">/{s.slug}</div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>

          {/* SECTION 3: ASSIGN MODELS */}
          <div className="space-y-2 pt-2 border-t border-[#E5E0D6]">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label className="text-xs font-semibold text-[#141413] flex items-center gap-1.5">
                <SlidersHorizontal className="size-3.5 text-[#c96442]" />
                <span>Phân quyền Models ({grantAllModels ? 'Tất cả (*)' : `${selectedModelIds.length}/${models.length}`}):</span>
              </label>

              <div className="flex items-center gap-3 text-xs">
                <label className="inline-flex items-center gap-1.5 cursor-pointer font-medium text-[#c96442]">
                  <input
                    type="checkbox"
                    checked={grantAllModels}
                    onChange={(e) => setGrantAllModels(e.target.checked)}
                    className="accent-[#c96442]"
                  />
                  <span>Cho phép tất cả Models (*)</span>
                </label>
                {!grantAllModels && (
                  <>
                    <button
                      type="button"
                      onClick={() => setSelectedModelIds(models.map((m) => m.id))}
                      className="text-[#5b5950] hover:text-[#141413] underline cursor-pointer"
                    >
                      Chọn tất cả ({models.length})
                    </button>
                    <button
                      type="button"
                      onClick={() => setSelectedModelIds([])}
                      className="text-[#5b5950] hover:text-[#141413] underline cursor-pointer"
                    >
                      Bỏ chọn
                    </button>
                  </>
                )}
              </div>
            </div>

            {!grantAllModels && (
              <div className="p-3.5 rounded-xl bg-[#FAF9F5] border border-[#E5E0D6] max-h-48 overflow-y-auto">
                <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-2">
                  {models.map((m) => {
                    const checked = selectedModelIds.includes(m.id);
                    return (
                      <div
                        key={m.id}
                        onClick={() => {
                          setSelectedModelIds((prev) =>
                            prev.includes(m.id) ? prev.filter((id) => id !== m.id) : [...prev, m.id]
                          );
                        }}
                        className={`flex items-start gap-2 p-2 rounded-lg border text-xs cursor-pointer transition ${
                          checked
                            ? 'bg-white border-[#c96442] text-[#141413] shadow-xs'
                            : 'bg-transparent border-transparent hover:bg-white/60 text-[#5b5950]'
                        }`}
                      >
                        {checked ? (
                          <CheckSquare className="size-3.5 text-[#c96442] shrink-0 mt-0.5" />
                        ) : (
                          <SquareIcon className="size-3.5 text-[#8a8780] shrink-0 mt-0.5" />
                        )}
                        <div className="min-w-0 flex-1">
                          <div className="font-medium truncate">{m.display_name || m.name}</div>
                          <div className="text-[10px] font-mono text-[#8a8780] truncate">{m.id}</div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}
          </div>

          {/* Form Actions */}
          <div className="flex items-center justify-end gap-3 pt-3 border-t border-[#E5E0D6]">
            <button
              type="button"
              onClick={() => setIsFormOpen(false)}
              className="px-4 py-2 rounded-xl text-xs text-[#5b5950] hover:bg-[#F5F4ED] cursor-pointer"
            >
              Hủy
            </button>
            <button
              type="submit"
              className="px-6 py-2 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-xs font-medium cursor-pointer"
            >
              {editingUserId ? 'Lưu phân quyền' : 'Tạo tài khoản'}
            </button>
          </div>
        </form>
      )}

      {/* USERS LIST */}
      <div className="space-y-3">
        {users.map((u) => {
          const isAllModels = (u.allowed_models || []).includes('*');
          const isAllTools = (u.allowed_tools || []).includes('*');
          const isAllSkills = (u.allowed_skills || []).includes('*');

          return (
            <div
              key={u.id}
              className="p-4 rounded-2xl bg-white border border-[#E5E0D6] shadow-xs flex flex-wrap items-center justify-between gap-4"
            >
              <div className="space-y-1.5 min-w-0 flex-1">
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
                      u.is_active ? 'bg-[#e8f2ec] text-[#2c6e49]' : 'bg-[#b53333]/10 text-[#b53333]'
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

                {/* Permissions Badges */}
                <div className="flex flex-wrap items-center gap-2 text-[11px]">
                  <span className="px-2 py-0.5 rounded-lg bg-[#FAF9F5] border border-[#E5E0D6] text-[#5b5950] font-mono">
                    Models: {isAllModels ? 'Tất cả (*)' : `${(u.allowed_models || []).length} models`}
                  </span>
                  <span className="px-2 py-0.5 rounded-lg bg-[#FAF9F5] border border-[#E5E0D6] text-[#5b5950] font-mono">
                    Tools: {isAllTools ? 'Tất cả (*)' : `${(u.allowed_tools || []).length} tools`}
                  </span>
                  <span className="px-2 py-0.5 rounded-lg bg-[#FAF9F5] border border-[#E5E0D6] text-[#5b5950] font-mono">
                    Skills: {isAllSkills ? 'Tất cả (*)' : `${(u.allowed_skills || []).length} skills`}
                  </span>
                </div>

                {/* LLM Provider & Key Monitoring */}
                <div className="flex flex-wrap items-center gap-2 pt-1 text-xs">
                  <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#F5F4ED] border border-[#E5E0D6]">
                    <Bot className="size-3.5 text-[#c96442]" />
                    <span className="font-semibold text-[#141413]">
                      {u.llm_provider ? u.llm_provider.toUpperCase() : 'Chưa cấu hình LLM'}
                    </span>
                    {u.llm_model && (
                      <span className="text-[11px] font-mono text-[#8a8780] bg-white px-1.5 py-0.5 rounded border border-[#E5E0D6]">
                        {u.llm_model}
                      </span>
                    )}
                  </div>

                  {u.has_llm_api_key ? (
                    <div className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-white border border-[#E5E0D6] font-mono text-[#3d3a35]">
                      <Key className="size-3 text-[#8a8780]" />
                      <span className="select-all">{revealedKeys[u.id] || u.llm_api_key_masked || '••••••••'}</span>
                      <button
                        type="button"
                        onClick={() => handleToggleRevealKey(u.id)}
                        disabled={loadingKeyUserId === u.id}
                        className="p-1 hover:text-[#141413] text-[#8a8780] cursor-pointer ml-1"
                        title={revealedKeys[u.id] ? 'Ẩn API Key' : 'Hiện API Key'}
                      >
                        {revealedKeys[u.id] ? <EyeOff className="size-3.5" /> : <Eye className="size-3.5" />}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleCopyUserKey(u.id)}
                        className="p-1 hover:text-[#c96442] text-[#8a8780] cursor-pointer"
                        title="Copy API Key"
                      >
                        {copiedUserId === u.id ? <Check className="size-3.5 text-green-600" /> : <Copy className="size-3.5" />}
                      </button>
                    </div>
                  ) : (
                    <span className="text-[11px] text-[#8a8780] italic">Chưa có API Key</span>
                  )}

                  {u.llm_host && (
                    <span className="text-[10px] font-mono text-[#8a8780] max-w-[200px] truncate" title={u.llm_host}>
                      Host: {u.llm_host}
                    </span>
                  )}
                </div>
              </div>

              {/* Action Buttons */}
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => openEditForm(u)}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#FAF9F5] hover:bg-[#F5F4ED] text-xs font-medium text-[#141413] border border-[#DCD4C2] cursor-pointer transition"
                >
                  <Edit3 className="size-3.5 text-[#c96442]" />
                  <span>Sửa phân quyền</span>
                </button>

                {u.is_locked ? (
                  <button
                    type="button"
                    onClick={() => handleToggleLock(u)}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-[#c96442] text-white text-xs font-medium cursor-pointer"
                  >
                    <Unlock className="size-3.5" />
                    <span>Mở khóa</span>
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => handleToggleLock(u)}
                    className="px-2.5 py-1.5 rounded-xl bg-[#FAF9F5] hover:bg-[#F5F4ED] text-xs text-[#5b5950] border border-[#E5E0D6] cursor-pointer"
                  >
                    {u.is_active ? 'Khóa' : 'Kích hoạt'}
                  </button>
                )}

                <button
                  type="button"
                  onClick={() => handleDeleteUser(u.id, u.username)}
                  className="p-2 rounded-xl text-[#8a8780] hover:text-[#b53333] hover:bg-[#b53333]/10 transition cursor-pointer"
                  title="Xóa tài khoản"
                >
                  <Trash2 className="size-4" />
                </button>
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
};
