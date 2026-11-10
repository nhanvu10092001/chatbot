/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useEffect, useCallback } from 'react';
import {
  X,
  Sliders,
  HelpCircle,
  User as UserIcon,
  ShieldCheck,
  KeyRound,
  Lock,
  Monitor,
  Trash2,
  Plus,
  Copy,
  Check,
  Loader2,
  CheckCircle2,
  AlertCircle,
  LogOut,
  RefreshCw,
} from 'lucide-react';
import { AuthSession, ModelConfig, UpstreamModelItem } from '../types';
import { setAccessToken } from '../authClient';

export type SettingsTabId = 'preferences' | 'profile' | 'security' | 'apikeys';

interface SettingsModalProps {
  isOpen: boolean;
  onClose: () => void;
  config: ModelConfig;
  onSaveConfig: (newConfig: ModelConfig) => void;
  apiBase?: string;
  authSession?: AuthSession | null;
  models?: UpstreamModelItem[];
  onProfileUpdated?: (updatedSession: AuthSession) => void;
  onLogoutAll?: () => void;
  initialTab?: SettingsTabId;
}

interface ActiveDeviceSession {
  id: string;
  user_agent: string;
  ip_address: string;
  created_at?: string | null;
  expires_at?: string | null;
  is_current?: boolean;
}

interface PersonalApiKeyItem {
  id: string;
  name: string;
  key_prefix: string;
  masked_key: string;
  is_active: boolean;
  usage_count: number;
  last_used_at?: string | null;
  created_at?: string | null;
}

export default function SettingsModal({
  isOpen,
  onClose,
  config,
  onSaveConfig,
  apiBase = '',
  authSession,
  models = [],
  onProfileUpdated,
  onLogoutAll,
  initialTab = 'preferences',
}: SettingsModalProps) {
  const [activeTab, setActiveTab] = useState<SettingsTabId>(initialTab);

  // Tab 1: Sampling & System Instruction
  const [systemInstruction, setSystemInstruction] = useState(config.systemInstruction);
  const [temperature, setTemperature] = useState(config.temperature);
  const [topP, setTopP] = useState(config.topP || 0.95);
  const [topK, setTopK] = useState(config.topK || 40);

  // Tab 2: Profile state
  const [fullName, setFullName] = useState('');
  const [username, setUsername] = useState('');
  const [email, setEmail] = useState('');
  const [defaultModel, setDefaultModel] = useState('');
  const [profileSaving, setProfileSaving] = useState(false);

  // Tab 3: Security & Sessions state
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmNewPassword, setConfirmNewPassword] = useState('');
  const [revokeOtherSessions, setRevokeOtherSessions] = useState(true);
  const [passwordSaving, setPasswordSaving] = useState(false);
  const [sessionsList, setSessionsList] = useState<ActiveDeviceSession[]>([]);
  const [sessionsLoading, setSessionsLoading] = useState(false);

  // Tab 4: Personal API Keys state
  const [personalKeys, setPersonalKeys] = useState<PersonalApiKeyItem[]>([]);
  const [keysLoading, setKeysLoading] = useState(false);
  const [newKeyName, setNewKeyName] = useState('');
  const [newlyCreatedKeyValue, setNewlyCreatedKeyValue] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState(false);
  const [keyCreating, setKeyCreating] = useState(false);

  // Feedback banners
  const [statusMsg, setStatusMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(
    null
  );

  useEffect(() => {
    if (isOpen) {
      if (initialTab === 'apikeys' && authSession?.role !== 'admin') {
        setActiveTab('preferences');
      } else {
        setActiveTab(initialTab);
      }
      setStatusMsg(null);
      setNewlyCreatedKeyValue(null);
      setSystemInstruction(config.systemInstruction);
      setTemperature(config.temperature);
      setTopP(config.topP || 0.95);
      setTopK(config.topK || 40);
      if (authSession) {
        setFullName(authSession.full_name || authSession.name || '');
        setUsername(authSession.username || '');
        setEmail(authSession.email || '');
        setDefaultModel(authSession.default_model || models[0]?.id || 'claude-sonnet-4-6');
      }
    }
  }, [isOpen, initialTab, config, authSession, models]);

  const loadActiveSessions = useCallback(async () => {
    if (!authSession) return;
    setSessionsLoading(true);
    try {
      const res = await fetch(`${apiBase}/api/auth/sessions`, { credentials: 'include' });
      if (res.ok) {
        const data = await res.json();
        setSessionsList(Array.isArray(data.sessions) ? data.sessions : []);
      }
    } catch {
      // ignore
    } finally {
      setSessionsLoading(false);
    }
  }, [apiBase, authSession]);

  const loadPersonalApiKeys = useCallback(async () => {
    if (!authSession) return;
    setKeysLoading(true);
    try {
      const res = await fetch(`${apiBase}/api/auth/api-keys`, { credentials: 'include' });
      if (res.ok) {
        const data = await res.json();
        setPersonalKeys(Array.isArray(data.keys) ? data.keys : []);
      }
    } catch {
      // ignore
    } finally {
      setKeysLoading(false);
    }
  }, [apiBase, authSession]);

  useEffect(() => {
    if (!isOpen) return;
    if (activeTab === 'security') {
      loadActiveSessions();
    } else if (activeTab === 'apikeys') {
      loadPersonalApiKeys();
    }
  }, [isOpen, activeTab, loadActiveSessions, loadPersonalApiKeys]);

  if (!isOpen) return null;

  const handleSavePreferences = () => {
    onSaveConfig({
      systemInstruction: systemInstruction.trim(),
      temperature,
      topP,
      topK,
    });
    onClose();
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setProfileSaving(true);
    setStatusMsg(null);
    try {
      const res = await fetch(`${apiBase}/api/auth/profile`, {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          full_name: fullName.trim(),
          username: username.trim().toLowerCase(),
          email: email.trim().toLowerCase(),
          default_model: defaultModel,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setStatusMsg({
          type: 'error',
          text: data.detail || 'Không thể cập nhật hồ sơ cá nhân.',
        });
        return;
      }
      if (data.access_token) {
        setAccessToken(data.access_token);
      }
      onProfileUpdated?.(data as AuthSession);
      setStatusMsg({ type: 'success', text: 'Đã lưu thông tin hồ sơ cá nhân thành công!' });
    } catch {
      setStatusMsg({ type: 'error', text: 'Lỗi kết nối khi cập nhật hồ sơ.' });
    } finally {
      setProfileSaving(false);
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!currentPassword || !newPassword) {
      setStatusMsg({ type: 'error', text: 'Vui lòng nhập mật khẩu hiện tại và mật khẩu mới.' });
      return;
    }
    if (newPassword.length < 8 || !/[A-Za-z]/.test(newPassword) || !/\d/.test(newPassword)) {
      setStatusMsg({
        type: 'error',
        text: 'Mật khẩu mới phải có ít nhất 8 ký tự, bao gồm chữ cái và chữ số.',
      });
      return;
    }
    if (newPassword !== confirmNewPassword) {
      setStatusMsg({ type: 'error', text: 'Mật khẩu xác nhận không khớp.' });
      return;
    }

    setPasswordSaving(true);
    setStatusMsg(null);
    try {
      const res = await fetch(`${apiBase}/api/auth/change-password`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
          revoke_other_sessions: revokeOtherSessions,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setStatusMsg({
          type: 'error',
          text: data.detail || 'Không thể đổi mật khẩu.',
        });
        return;
      }
      setCurrentPassword('');
      setNewPassword('');
      setConfirmNewPassword('');
      setStatusMsg({
        type: 'success',
        text: 'Đổi mật khẩu thành công! Các phiên trên thiết bị khác đã được thu hồi.',
      });
      loadActiveSessions();
    } catch {
      setStatusMsg({ type: 'error', text: 'Lỗi kết nối máy chủ.' });
    } finally {
      setPasswordSaving(false);
    }
  };

  const handleRevokeSession = async (sessionId: string, isCurrent?: boolean) => {
    try {
      const res = await fetch(`${apiBase}/api/auth/sessions/${encodeURIComponent(sessionId)}`, {
        method: 'DELETE',
        credentials: 'include',
      });
      if (res.ok) {
        if (isCurrent && onLogoutAll) {
          onLogoutAll();
          return;
        }
        loadActiveSessions();
        setStatusMsg({ type: 'success', text: 'Đã thu hồi phiên đăng nhập thiết bị.' });
      }
    } catch {
      setStatusMsg({ type: 'error', text: 'Không thể thu hồi phiên đăng nhập.' });
    }
  };

  const handleLogoutAllDevices = async () => {
    try {
      const res = await fetch(`${apiBase}/api/auth/logout-all`, {
        method: 'POST',
        credentials: 'include',
      });
      if (res.ok) {
        onClose();
        onLogoutAll?.();
      }
    } catch {
      setStatusMsg({ type: 'error', text: 'Không thể đăng xuất tất cả thiết bị.' });
    }
  };

  const handleCreatePersonalKey = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newKeyName.trim()) return;
    setKeyCreating(true);
    setStatusMsg(null);
    try {
      const res = await fetch(`${apiBase}/api/auth/api-keys`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({ name: newKeyName.trim() }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        setStatusMsg({ type: 'error', text: data.detail || 'Không thể tạo API Key.' });
        return;
      }
      setNewKeyName('');
      setNewlyCreatedKeyValue(data.key_value || null);
      loadPersonalApiKeys();
      setStatusMsg({
        type: 'success',
        text: 'Đã tạo Personal API Key mới! Hãy sao chép và lưu lại ngay.',
      });
    } catch {
      setStatusMsg({ type: 'error', text: 'Lỗi kết nối khi tạo API Key.' });
    } finally {
      setKeyCreating(false);
    }
  };

  const handleDeletePersonalKey = async (keyId: string) => {
    try {
      const res = await fetch(`${apiBase}/api/auth/api-keys/${encodeURIComponent(keyId)}`, {
        method: 'DELETE',
        credentials: 'include',
      });
      if (res.ok) {
        loadPersonalApiKeys();
        setStatusMsg({ type: 'success', text: 'Đã thu hồi và xóa Personal API Key.' });
      }
    } catch {
      setStatusMsg({ type: 'error', text: 'Không thể xóa API Key.' });
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#141413]/40 backdrop-blur-[2px] transition-opacity duration-200 font-sans">
      <div
        className="relative w-full max-w-2xl bg-[#FAF9F5] dark:bg-zinc-900 border border-[#DCD4C2] dark:border-zinc-800 rounded-2xl shadow-[0_16px_48px_rgba(20,20,19,0.16)] overflow-hidden flex flex-col max-h-[90vh] text-[#141413] dark:text-[#F5F4ED]"
        id="settings-modal"
      >
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 bg-[#F5F4ED] dark:bg-zinc-950 border-b border-[#E5E0D6] dark:border-zinc-800">
          <div className="flex items-center gap-2.5">
            <Sliders className="w-4 h-4 text-[#c96442]" />
            <h2 className="font-serif text-lg font-medium">
              Settings, Account &amp; Security
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-[#5b5950] dark:text-zinc-400 hover:text-[#141413] dark:hover:text-white hover:bg-[#EAE4D3] dark:hover:bg-zinc-800 p-1.5 rounded-lg transition cursor-pointer"
            id="close-settings-btn"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Navigation Tabs */}
        <div className="grid grid-cols-4 gap-1 px-4 py-2 bg-[#EAE4D3]/55 dark:bg-zinc-800/70 border-b border-[#E5E0D6] dark:border-zinc-800 text-xs">
          <button
            type="button"
            onClick={() => {
              setActiveTab('preferences');
              setStatusMsg(null);
            }}
            className={`flex items-center justify-center gap-1.5 py-2 px-2 rounded-xl font-medium transition cursor-pointer ${
              activeTab === 'preferences'
                ? 'bg-white dark:bg-zinc-900 text-[#141413] dark:text-white shadow-2xs'
                : 'text-[#5b5950] dark:text-zinc-400 hover:text-[#141413] dark:hover:text-white'
            }`}
            id="settings-tab-preferences"
          >
            <Sliders className="size-3.5 text-[#c96442]" />
            <span className="truncate">Prompt &amp; Model</span>
          </button>

          <button
            type="button"
            onClick={() => {
              setActiveTab('profile');
              setStatusMsg(null);
            }}
            className={`flex items-center justify-center gap-1.5 py-2 px-2 rounded-xl font-medium transition cursor-pointer ${
              activeTab === 'profile'
                ? 'bg-white dark:bg-zinc-900 text-[#141413] dark:text-white shadow-2xs'
                : 'text-[#5b5950] dark:text-zinc-400 hover:text-[#141413] dark:hover:text-white'
            }`}
            id="settings-tab-profile"
          >
            <UserIcon className="size-3.5 text-[#c96442]" />
            <span className="truncate">Hồ sơ (Profile)</span>
          </button>

          <button
            type="button"
            onClick={() => {
              setActiveTab('security');
              setStatusMsg(null);
            }}
            className={`flex items-center justify-center gap-1.5 py-2 px-2 rounded-xl font-medium transition cursor-pointer ${
              activeTab === 'security'
                ? 'bg-white dark:bg-zinc-900 text-[#141413] dark:text-white shadow-2xs'
                : 'text-[#5b5950] dark:text-zinc-400 hover:text-[#141413] dark:hover:text-white'
            }`}
            id="settings-tab-security"
          >
            <ShieldCheck className="size-3.5 text-[#c96442]" />
            <span className="truncate">Bảo mật &amp; Thiết bị</span>
          </button>

          {authSession?.role === 'admin' && (
            <button
              type="button"
              onClick={() => {
                setActiveTab('apikeys');
                setStatusMsg(null);
              }}
              className={`flex items-center justify-center gap-1.5 py-2 px-2 rounded-xl font-medium transition cursor-pointer ${
                activeTab === 'apikeys'
                  ? 'bg-white dark:bg-zinc-900 text-[#141413] dark:text-white shadow-2xs'
                  : 'text-[#5b5950] dark:text-zinc-400 hover:text-[#141413] dark:hover:text-white'
              }`}
              id="settings-tab-apikeys"
            >
              <KeyRound className="size-3.5 text-[#c96442]" />
              <span className="truncate">Personal API Keys</span>
            </button>
          )}
        </div>

        {/* Scrollable Content */}
        <div className="p-6 overflow-y-auto space-y-5 flex-1 bg-[#FAF9F5] dark:bg-zinc-900">
          {statusMsg && (
            <div
              className={`flex items-center gap-2 p-3 rounded-xl text-xs border ${
                statusMsg.type === 'success'
                  ? 'bg-[#2c6e49]/10 border-[#2c6e49]/30 text-[#2c6e49] dark:text-emerald-400'
                  : 'bg-[#b53333]/10 border-[#b53333]/30 text-[#b53333] dark:text-red-400'
              }`}
            >
              {statusMsg.type === 'success' ? (
                <CheckCircle2 className="size-4 shrink-0" />
              ) : (
                <AlertCircle className="size-4 shrink-0" />
              )}
              <span>{statusMsg.text}</span>
            </div>
          )}

          {/* TAB 1: PREFERENCES */}
          {activeTab === 'preferences' && (
            <div className="space-y-6">
              <div className="space-y-2.5 pb-6 border-b border-[#E5E0D6] dark:border-zinc-800">
                <div className="flex items-center justify-between font-medium text-sm">
                  <h3>Custom System Instructions</h3>
                  <span title="Defines the role, response style, and answer format for Claude.">
                    <HelpCircle className="w-4 h-4 text-[#8a8780] hover:text-[#141413] dark:hover:text-white transition cursor-help" />
                  </span>
                </div>
                <p className="text-xs text-[#5b5950] dark:text-zinc-400">
                  What would you like Claude to know about you or how it should format its responses?
                </p>
                <textarea
                  placeholder="Example: Write concise, well-structured answers with clear examples..."
                  value={systemInstruction}
                  onChange={(e) => setSystemInstruction(e.target.value)}
                  className="w-full h-28 bg-white dark:bg-zinc-950 border border-[#E5E0D6] dark:border-zinc-700 focus:border-[#c96442] rounded-xl px-3.5 py-2.5 text-sm text-[#141413] dark:text-white placeholder:text-[#8a8780] focus:outline-none transition resize-none leading-relaxed"
                  id="system-instruction-textarea"
                />
              </div>

              <div className="space-y-4">
                <h3 className="text-sm font-medium">Sampling Parameters</h3>
                <div className="space-y-2">
                  <div className="flex items-center justify-between text-xs">
                    <span className="font-medium">Temperature: {temperature.toFixed(1)}</span>
                    <span className="text-[#8a8780]">Precise (0.0) — Creative (2.0)</span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="2"
                    step="0.1"
                    value={temperature}
                    onChange={(e) => setTemperature(parseFloat(e.target.value))}
                    className="w-full cursor-pointer"
                    id="temperature-slider"
                  />
                </div>

                <div className="grid grid-cols-2 gap-4 pt-2">
                  <div className="space-y-2">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium">Top P: {topP.toFixed(2)}</span>
                    </div>
                    <input
                      type="range"
                      min="0"
                      max="1"
                      step="0.05"
                      value={topP}
                      onChange={(e) => setTopP(parseFloat(e.target.value))}
                      className="w-full cursor-pointer"
                      id="topp-slider"
                    />
                  </div>

                  <div className="space-y-2">
                    <div className="flex items-center justify-between text-xs">
                      <span className="font-medium">Top K: {topK}</span>
                    </div>
                    <input
                      type="range"
                      min="1"
                      max="100"
                      step="1"
                      value={topK}
                      onChange={(e) => setTopK(parseInt(e.target.value))}
                      className="w-full cursor-pointer"
                      id="topk-slider"
                    />
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* TAB 2: PROFILE */}
          {activeTab === 'profile' && (
            <form onSubmit={handleSaveProfile} className="space-y-4">
              <div className="flex items-center gap-3 p-3.5 rounded-xl bg-[#EAE4D3]/50 dark:bg-zinc-800/60 border border-[#DCD4C2] dark:border-zinc-700">
                <div className="size-10 rounded-xl bg-[#c96442]/15 text-[#c96442] flex items-center justify-center font-serif text-lg font-semibold uppercase">
                  {(fullName || username || 'U').slice(0, 1)}
                </div>
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-medium flex items-center gap-2">
                    <span>{fullName || username}</span>
                    <span className="px-2 py-0.5 rounded-full bg-[#c96442]/15 text-[#c96442] text-[10px] font-mono uppercase">
                      {authSession?.role || 'user'}
                    </span>
                  </div>
                  <div className="text-xs text-[#5b5950] dark:text-zinc-400 font-mono truncate">
                    ID: {authSession?.id}
                  </div>
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                <div className="space-y-1">
                  <label className="block text-xs font-medium text-[#3d3a35] dark:text-zinc-300">
                    Họ và tên hiển thị (Full Name)
                  </label>
                  <input
                    type="text"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 focus:border-[#c96442] rounded-xl px-3.5 py-2 text-sm focus:outline-none"
                    id="profile-fullname-input"
                  />
                </div>

                <div className="space-y-1">
                  <label className="block text-xs font-medium text-[#3d3a35] dark:text-zinc-300">
                    Username
                  </label>
                  <input
                    type="text"
                    value={username}
                    onChange={(e) => setUsername(e.target.value)}
                    className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 focus:border-[#c96442] rounded-xl px-3.5 py-2 text-sm font-mono focus:outline-none"
                    id="profile-username-input"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                <div className="space-y-1">
                  <label className="block text-xs font-medium text-[#3d3a35] dark:text-zinc-300">
                    Địa chỉ Email
                  </label>
                  <input
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 focus:border-[#c96442] rounded-xl px-3.5 py-2 text-sm focus:outline-none"
                    id="profile-email-input"
                  />
                </div>

                <div className="space-y-1">
                  <label className="block text-xs font-medium text-[#3d3a35] dark:text-zinc-300">
                    Model mặc định khi mở hội thoại
                  </label>
                  <select
                    value={defaultModel}
                    onChange={(e) => setDefaultModel(e.target.value)}
                    className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 focus:border-[#c96442] rounded-xl px-3 py-2 text-sm focus:outline-none"
                    id="profile-default-model-select"
                  >
                    {models.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.display_name || m.name}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <div className="flex justify-end pt-2">
                <button
                  type="submit"
                  disabled={profileSaving}
                  className="flex items-center gap-2 px-4 py-2 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-xs font-medium transition disabled:opacity-50 cursor-pointer"
                  id="save-profile-btn"
                >
                  {profileSaving && <Loader2 className="size-3.5 animate-spin" />}
                  <span>Lưu hồ sơ cá nhân</span>
                </button>
              </div>
            </form>
          )}

          {/* TAB 3: SECURITY & ACTIVE SESSIONS */}
          {activeTab === 'security' && (
            <div className="space-y-6">
              {/* Change Password Form */}
              <form
                onSubmit={handleChangePassword}
                className="space-y-3.5 pb-6 border-b border-[#E5E0D6] dark:border-zinc-800"
              >
                <div className="flex items-center gap-2 text-sm font-medium">
                  <Lock className="size-4 text-[#c96442]" />
                  <h3>Đổi mật khẩu (Argon2id)</h3>
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                  <div className="space-y-1">
                    <label className="block text-xs text-[#5b5950] dark:text-zinc-400">
                      Mật khẩu hiện tại *
                    </label>
                    <input
                      type="password"
                      value={currentPassword}
                      onChange={(e) => setCurrentPassword(e.target.value)}
                      placeholder="••••••••"
                      className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 rounded-xl px-3 py-2 text-xs focus:outline-none focus:border-[#c96442]"
                      id="security-current-password-input"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="block text-xs text-[#5b5950] dark:text-zinc-400">
                      Mật khẩu mới (&gt;= 8 ký tự) *
                    </label>
                    <input
                      type="password"
                      value={newPassword}
                      onChange={(e) => setNewPassword(e.target.value)}
                      placeholder="Mật khẩu mới"
                      className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 rounded-xl px-3 py-2 text-xs focus:outline-none focus:border-[#c96442]"
                      id="security-new-password-input"
                    />
                  </div>
                  <div className="space-y-1">
                    <label className="block text-xs text-[#5b5950] dark:text-zinc-400">
                      Xác nhận mật khẩu mới *
                    </label>
                    <input
                      type="password"
                      value={confirmNewPassword}
                      onChange={(e) => setConfirmNewPassword(e.target.value)}
                      placeholder="Nhập lại mật khẩu"
                      className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 rounded-xl px-3 py-2 text-xs focus:outline-none focus:border-[#c96442]"
                      id="security-confirm-password-input"
                    />
                  </div>
                </div>

                <div className="flex items-center justify-between pt-1">
                  <label className="inline-flex items-center gap-2 text-xs text-[#5b5950] dark:text-zinc-400 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={revokeOtherSessions}
                      onChange={(e) => setRevokeOtherSessions(e.target.checked)}
                      className="rounded border-[#DCD4C2] text-[#c96442] cursor-pointer"
                    />
                    <span>Tự động đăng xuất khỏi tất cả các thiết bị khác sau khi đổi mật khẩu</span>
                  </label>
                  <button
                    type="submit"
                    disabled={passwordSaving}
                    className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-xs font-medium transition disabled:opacity-50 cursor-pointer"
                    id="security-change-password-btn"
                  >
                    {passwordSaving && <Loader2 className="size-3.5 animate-spin" />}
                    <span>Cập nhật mật khẩu</span>
                  </button>
                </div>
              </form>

              {/* Active Device Sessions */}
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-sm font-medium">
                    <Monitor className="size-4 text-[#c96442]" />
                    <h3>Phiên đăng nhập &amp; Thiết bị đang hoạt động ({sessionsList.length})</h3>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={loadActiveSessions}
                      className="p-1.5 rounded-lg border border-[#DCD4C2] dark:border-zinc-700 text-xs hover:bg-[#EAE4D3]/60 dark:hover:bg-zinc-800 cursor-pointer"
                      title="Làm mới danh sách phiên"
                    >
                      <RefreshCw className={`size-3.5 ${sessionsLoading ? 'animate-spin' : ''}`} />
                    </button>
                    <button
                      type="button"
                      onClick={handleLogoutAllDevices}
                      className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg bg-[#b53333]/10 hover:bg-[#b53333]/20 text-[#b53333] dark:text-red-400 text-xs font-medium transition cursor-pointer"
                      id="security-logout-all-btn"
                    >
                      <LogOut className="size-3.5" />
                      <span>Đăng xuất mọi thiết bị</span>
                    </button>
                  </div>
                </div>

                <div className="space-y-2 max-h-52 overflow-y-auto pr-1">
                  {sessionsList.map((sess) => (
                    <div
                      key={sess.id}
                      className="flex items-center justify-between gap-3 p-3 rounded-xl bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-800 text-xs"
                    >
                      <div className="min-w-0 flex-1 space-y-0.5">
                        <div className="flex items-center gap-2 font-medium truncate">
                          <span className="truncate">{sess.user_agent || 'Browser Session'}</span>
                          {sess.is_current && (
                            <span className="px-2 py-0.5 rounded-full bg-[#2c6e49]/15 text-[#2c6e49] dark:text-emerald-400 text-[10px] font-mono shrink-0">
                              Thiết bị này
                            </span>
                          )}
                        </div>
                        <div className="text-[11px] text-[#8a8780] font-mono">
                          IP: {sess.ip_address} • Hết hạn:{' '}
                          {sess.expires_at
                            ? new Date(sess.expires_at).toLocaleDateString('vi-VN')
                            : 'N/A'}
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleRevokeSession(sess.id, sess.is_current)}
                        className="px-2.5 py-1.5 rounded-lg border border-[#DCD4C2] dark:border-zinc-700 hover:border-[#b53333] hover:text-[#b53333] text-[11px] font-medium transition cursor-pointer shrink-0"
                      >
                        {sess.is_current ? 'Đăng xuất' : 'Thu hồi'}
                      </button>
                    </div>
                  ))}
                  {!sessionsLoading && sessionsList.length === 0 && (
                    <p className="text-xs text-[#8a8780] py-2">
                      Không có phiên đăng nhập nào đang hoạt động.
                    </p>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* TAB 4: PERSONAL API KEYS (ADMIN ONLY) */}
          {activeTab === 'apikeys' && authSession?.role === 'admin' && (
            <div className="space-y-5">
              <form onSubmit={handleCreatePersonalKey} className="space-y-2.5">
                <label className="block text-xs font-medium text-[#3d3a35] dark:text-zinc-300">
                  Tạo Personal API Key mới (kế thừa quyền truy cập tài khoản của bạn)
                </label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={newKeyName}
                    onChange={(e) => setNewKeyName(e.target.value)}
                    placeholder="Ví dụ: Laptop cá nhân, CLI Script..."
                    className="flex-1 bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 focus:border-[#c96442] rounded-xl px-3.5 py-2 text-xs focus:outline-none"
                    id="personal-apikey-name-input"
                  />
                  <button
                    type="submit"
                    disabled={keyCreating || !newKeyName.trim()}
                    className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-xs font-medium transition disabled:opacity-50 cursor-pointer"
                    id="create-personal-apikey-btn"
                  >
                    {keyCreating ? (
                      <Loader2 className="size-3.5 animate-spin" />
                    ) : (
                      <Plus className="size-3.5" />
                    )}
                    <span>Tạo Key</span>
                  </button>
                </div>
              </form>

              {newlyCreatedKeyValue && (
                <div className="p-3.5 rounded-xl bg-[#EAE4D3]/85 dark:bg-zinc-800 border border-[#c96442]/40 flex items-center justify-between gap-2">
                  <div className="min-w-0 flex-1">
                    <div className="text-[11px] font-medium text-[#c96442]">
                      Personal API Key vừa tạo (Sao chép ngay):
                    </div>
                    <div className="font-mono text-xs font-bold truncate mt-0.5">
                      {newlyCreatedKeyValue}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      navigator.clipboard?.writeText(newlyCreatedKeyValue);
                      setCopiedKey(true);
                      setTimeout(() => setCopiedKey(false), 1800);
                    }}
                    className="flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-white dark:bg-zinc-900 border border-[#DCD4C2] dark:border-zinc-700 text-xs font-medium cursor-pointer shrink-0"
                  >
                    {copiedKey ? (
                      <>
                        <Check className="size-3.5 text-[#2c6e49]" />
                        <span>Đã chép</span>
                      </>
                    ) : (
                      <>
                        <Copy className="size-3.5" />
                        <span>Copy Key</span>
                      </>
                    )}
                  </button>
                </div>
              )}

              <div className="space-y-2">
                <div className="text-xs font-medium text-[#5b5950] dark:text-zinc-400">
                  Danh sách Personal API Keys của bạn ({personalKeys.length})
                </div>
                <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                  {personalKeys.map((k) => (
                    <div
                      key={k.id}
                      className="flex items-center justify-between gap-3 p-3 rounded-xl bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-800 text-xs"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="font-medium truncate">{k.name}</div>
                        <div className="text-[11px] text-[#8a8780] font-mono">
                          {k.masked_key} • Đã dùng: {k.usage_count} lần
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() => handleDeletePersonalKey(k.id)}
                        className="p-1.5 rounded-lg text-[#8a8780] hover:text-[#b53333] hover:bg-[#b53333]/10 transition cursor-pointer"
                        title="Thu hồi và xóa API Key"
                      >
                        <Trash2 className="size-4" />
                      </button>
                    </div>
                  ))}
                  {!keysLoading && personalKeys.length === 0 && (
                    <p className="text-xs text-[#8a8780] py-3">
                      Bạn chưa tạo Personal API Key nào.
                    </p>
                  )}
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex justify-end gap-2.5 px-6 py-4 bg-[#F5F4ED] dark:bg-zinc-950 border-t border-[#E5E0D6] dark:border-zinc-800">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 bg-white dark:bg-zinc-900 hover:bg-[#EAE4D3]/60 dark:hover:bg-zinc-800 border border-[#DCD4C2] dark:border-zinc-700 text-xs font-medium rounded-xl transition cursor-pointer"
            id="cancel-settings-btn"
          >
            Close
          </button>
          {activeTab === 'preferences' && (
            <button
              type="button"
              onClick={handleSavePreferences}
              className="px-4 py-2 bg-[#c96442] hover:bg-[#b1573a] text-white text-xs font-medium rounded-xl transition cursor-pointer"
              id="save-settings-btn"
            >
              Save changes
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
