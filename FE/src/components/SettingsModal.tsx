/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useEffect, useCallback, useRef } from 'react';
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
  Bot,
  Cpu,
  Eye,
  EyeOff,
  Sparkles,
  Server,
  ChevronDown,
  Search,
} from 'lucide-react';
import { AuthSession, ModelConfig, UpstreamModelItem, SupportedProviderItem, ProviderModelItem, UserConfiguredProviderItem } from '../types';
import { setAccessToken } from '../authClient';
import {
  fetchUserLLMSettings,
  fetchSupportedProviders,
  fetchProviderModels,
  saveUserLLMSettings,
  deleteUserLLMSettings,
  activateUserProvider,
  deleteUserProvider,
} from '../api/userApi';

const DEFAULT_PROVIDERS_LIST: SupportedProviderItem[] = [
  { id: 'openai', name: 'OpenAI', default_host: 'https://api.openai.com/v1', requires_api_key: true, key_prefix_hint: 'sk-...', description: 'Các mô hình GPT-4o, GPT-4o-mini, o1, o3-mini từ OpenAI' },
  { id: 'anthropic', name: 'Anthropic Claude', default_host: 'https://api.anthropic.com', requires_api_key: true, key_prefix_hint: 'sk-ant-...', description: 'Mô hình Claude 3.5 Sonnet, Claude 3.5 Haiku, Claude 3 Opus' },
  { id: 'google_genai', name: 'Google Gemini', default_host: 'https://generativelanguage.googleapis.com', requires_api_key: true, key_prefix_hint: 'AIza...', description: 'Mô hình Gemini 2.0 Flash, Gemini 1.5 Pro, Gemini 1.5 Flash' },
  { id: 'groq', name: 'Groq', default_host: 'https://api.groq.com/openai/v1', requires_api_key: true, key_prefix_hint: 'gsk_...', description: 'Suy luận siêu tốc trên chip LPU (Llama 3.3, Mixtral, DeepSeek Distill)' },
  { id: 'mistral', name: 'Mistral AI', default_host: 'https://api.mistral.ai/v1', requires_api_key: true, key_prefix_hint: '...', description: 'Mô hình Mistral Large, Codestral, Mistral Small, Pixtral' },
  { id: 'ollama', name: 'Ollama (Local / Remote)', default_host: 'http://localhost:11434', requires_api_key: false, key_prefix_hint: 'Không bắt buộc', description: 'Mô hình mã nguồn mở chạy local/remote (Llama 3.2, Qwen 2.5, DeepSeek R1)' },
  { id: 'deepseek', name: 'DeepSeek', default_host: 'https://api.deepseek.com', requires_api_key: true, key_prefix_hint: 'sk-...', description: 'DeepSeek-V3 (chat) và DeepSeek-R1 (suy luận sâu) chính hãng' },
  { id: 'openrouter', name: 'OpenRouter', default_host: 'https://openrouter.ai/api/v1', requires_api_key: true, key_prefix_hint: 'sk-or-...', description: 'Cổng kết nối hơn 200+ mô hình hàng đầu thế giới' },
  { id: 'together', name: 'Together AI', default_host: 'https://api.together.xyz/v1', requires_api_key: true, key_prefix_hint: '...', description: 'Mô hình Llama 3.1, Qwen và các checkpoint opensource trên Together Cloud' },
  { id: 'custom_openai', name: 'Custom OpenAI-Compatible', default_host: 'http://localhost:8000/v1', requires_api_key: false, key_prefix_hint: 'Tùy chọn', description: 'Tương thích API OpenAI (vLLM, LM Studio, LiteLLM, FastChat, TGI)' },
];

export type SettingsTabId = 'provider' | 'preferences' | 'profile' | 'security' | 'apikeys';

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

  // Tab 0: AI Provider & Model State
  const [supportedProviders, setSupportedProviders] = useState<SupportedProviderItem[]>(DEFAULT_PROVIDERS_LIST);
  const [configuredProviders, setConfiguredProviders] = useState<UserConfiguredProviderItem[]>([]);
  const [selectedProvider, setSelectedProvider] = useState<string>('google_genai');
  const [providerHost, setProviderHost] = useState<string>('');
  const [providerApiKey, setProviderApiKey] = useState<string>('');
  const [showApiKey, setShowApiKey] = useState<boolean>(false);
  const [hasSavedKey, setHasSavedKey] = useState<boolean>(false);
  const [savedMaskedKey, setSavedMaskedKey] = useState<string>('');
  const [fetchedModels, setFetchedModels] = useState<ProviderModelItem[]>([]);
  const [selectedModel, setSelectedModel] = useState<string>('');
  const [fetchingModels, setFetchingModels] = useState<boolean>(false);
  const [savingProvider, setSavingProvider] = useState<boolean>(false);
  const [hasConfiguredLLM, setHasConfiguredLLM] = useState<boolean>(false);
  const [isProviderDropdownOpen, setIsProviderDropdownOpen] = useState<boolean>(false);
  const [providerSearchQuery, setProviderSearchQuery] = useState<string>('');
  const providerDropdownRef = useRef<HTMLDivElement>(null);

  // Close provider dropdown when clicking outside
  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (
        providerDropdownRef.current &&
        !providerDropdownRef.current.contains(event.target as Node)
      ) {
        setIsProviderDropdownOpen(false);
      }
    };
    if (isProviderDropdownOpen) {
      document.addEventListener('mousedown', handleClickOutside);
    }
    return () => {
      document.removeEventListener('mousedown', handleClickOutside);
    };
  }, [isProviderDropdownOpen]);

  // Feedback banners
  const [statusMsg, setStatusMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(
    null
  );

  const loadUserLLMConfig = useCallback(async () => {
    try {
      const data = await fetchUserLLMSettings(apiBase);
      if (data) {
        if (Array.isArray(data.configured_providers)) {
          setConfiguredProviders(data.configured_providers);
        }
        if (Array.isArray(data.supported_providers) && data.supported_providers.length > 0) {
          setSupportedProviders(data.supported_providers);
        } else {
          const provs = await fetchSupportedProviders(apiBase);
          if (provs && provs.length > 0) {
            setSupportedProviders(provs);
          }
        }
        if (data.provider) {
          setSelectedProvider(data.provider);
          setProviderHost(data.host || '');
          setSavedMaskedKey(data.api_key_masked || '');
          setHasSavedKey(data.has_api_key);
          setSelectedModel(data.model || '');
          setHasConfiguredLLM(data.has_configured);
          if (Array.isArray(data.models_cache) && data.models_cache.length > 0) {
            setFetchedModels(data.models_cache);
          }
        } else if (data.supported_providers && data.supported_providers.length > 0) {
          const defP = data.supported_providers[0];
          setSelectedProvider(defP.id);
          setProviderHost(defP.default_host);
        }
      }
    } catch {
      // ignore
    }
  }, [apiBase]);

  useEffect(() => {
    if (isOpen) {
      loadUserLLMConfig();
      if (!authSession?.has_llm_configured) {
        setActiveTab('provider');
      } else if (initialTab === 'apikeys' && authSession?.role !== 'admin') {
        setActiveTab('provider');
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
        setDefaultModel(authSession.default_model || models[0]?.id || '');
      }
    }
  }, [isOpen, initialTab, config, authSession, models, loadUserLLMConfig]);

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

  const currentProviderMeta = supportedProviders.find((p) => p.id === selectedProvider);

  const handleProviderSelectChange = (newP: string) => {
    setSelectedProvider(newP);
    const existing = configuredProviders.find((p) => p.provider === newP);
    const meta = supportedProviders.find((p) => p.id === newP);
    if (existing) {
      setProviderHost(existing.host || (meta ? meta.default_host : ''));
      setSavedMaskedKey(existing.api_key_masked || '');
      setHasSavedKey(existing.has_api_key);
      setSelectedModel(existing.model || '');
      setFetchedModels(existing.models_cache || []);
      setProviderApiKey('');
    } else {
      if (meta) {
        setProviderHost(meta.default_host);
      }
      setFetchedModels([]);
      setSelectedModel('');
      setProviderApiKey('');
      setHasSavedKey(false);
      setSavedMaskedKey('');
    }
  };

  const handleActivateProvider = async (providerId: string) => {
    setStatusMsg(null);
    try {
      await activateUserProvider(apiBase, providerId);
      setStatusMsg({ type: 'success', text: `Đã kích hoạt nhà cung cấp ${providerId}!` });
      await loadUserLLMConfig();
      if (authSession && onProfileUpdated) {
        const activeItem = configuredProviders.find((p) => p.provider === providerId);
        onProfileUpdated({
          ...authSession,
          has_llm_configured: true,
          llm_provider: providerId,
          llm_model: activeItem?.model || authSession.default_model,
          default_model: activeItem?.model || authSession.default_model,
        });
      }
    } catch (err: any) {
      setStatusMsg({ type: 'error', text: err.message || 'Không thể kích hoạt nhà cung cấp.' });
    }
  };

  const handleDeleteProvider = async (providerId: string) => {
    if (!confirm(`Bạn có chắc chắn muốn xóa cấu hình nhà cung cấp ${providerId}?`)) return;
    setStatusMsg(null);
    try {
      await deleteUserProvider(apiBase, providerId);
      setStatusMsg({ type: 'success', text: `Đã xóa cấu hình nhà cung cấp ${providerId}.` });
      await loadUserLLMConfig();
    } catch (err: any) {
      setStatusMsg({ type: 'error', text: err.message || 'Không thể xóa nhà cung cấp.' });
    }
  };

  const handleFetchModels = async () => {
    if (!selectedProvider) return;
    setFetchingModels(true);
    setStatusMsg(null);
    try {
      const data = await fetchProviderModels(apiBase, selectedProvider, providerHost, providerApiKey);
      const mList = Array.isArray(data.models) ? data.models : [];
      setFetchedModels(mList);
      if (mList.length > 0) {
        if (!selectedModel || !mList.some((m) => m.id === selectedModel)) {
          setSelectedModel(mList[0].id);
        }
        setStatusMsg({
          type: 'success',
          text: data.message || `Đã kết nối thành công và tải được ${mList.length} models!`,
        });
      } else {
        setStatusMsg({ type: 'error', text: 'Không tìm thấy model nào từ nhà cung cấp này.' });
      }
    } catch (err: any) {
      setStatusMsg({ type: 'error', text: err.message || 'Không thể lấy danh sách models từ Provider.' });
    } finally {
      setFetchingModels(false);
    }
  };

  const handleSaveProviderConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedProvider) return;
    if (!selectedModel) {
      setStatusMsg({
        type: 'error',
        text: 'Vui lòng bấm "Kết nối & Tải danh sách Models" và chọn một Model từ danh sách trước khi lưu.',
      });
      return;
    }
    setSavingProvider(true);
    setStatusMsg(null);
    try {
      const res = await saveUserLLMSettings(apiBase, {
        provider: selectedProvider,
        host: providerHost.trim() || undefined,
        api_key: providerApiKey.trim() || undefined,
        model: selectedModel,
        models_cache: fetchedModels,
      });
      setHasConfiguredLLM(true);
      await loadUserLLMConfig();
      setStatusMsg({
        type: 'success',
        text: res.message || 'Đã lưu cấu hình Nhà cung cấp AI thành công!',
      });
      if (authSession && onProfileUpdated) {
        onProfileUpdated({
          ...authSession,
          has_llm_configured: true,
          llm_provider: selectedProvider,
          llm_model: selectedModel,
          default_model: selectedModel,
          models: fetchedModels.map((m) => ({
            id: m.id,
            name: m.name,
            display_name: m.name,
            supports_vision: m.supports_vision,
            supports_thinking: m.supports_thinking,
          })),
        });
      }
    } catch (err: any) {
      setStatusMsg({ type: 'error', text: err.message || 'Lưu cấu hình thất bại.' });
    } finally {
      setSavingProvider(false);
    }
  };

  const handleResetProviderConfig = async () => {
    if (!confirm('Bạn có chắc chắn muốn xóa cấu hình LLM cá nhân?')) return;
    try {
      await deleteUserLLMSettings(apiBase);
      setHasConfiguredLLM(false);
      setSelectedModel('');
      setFetchedModels([]);
      setProviderApiKey('');
      setHasSavedKey(false);
      setSavedMaskedKey('');
      await loadUserLLMConfig();
      setStatusMsg({ type: 'success', text: 'Đã xóa cấu hình LLM cá nhân.' });
      if (authSession && onProfileUpdated) {
        onProfileUpdated({
          ...authSession,
          has_llm_configured: false,
          llm_provider: '',
          llm_model: '',
          default_model: '',
          models: [],
        });
      }
    } catch (err: any) {
      setStatusMsg({ type: 'error', text: err.message || 'Không thể xóa cấu hình.' });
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
        <div className="flex flex-wrap items-center gap-1 px-4 py-2 bg-[#EAE4D3]/55 dark:bg-zinc-800/70 border-b border-[#E5E0D6] dark:border-zinc-800 text-xs">
          <button
            type="button"
            onClick={() => {
              setActiveTab('provider');
              setStatusMsg(null);
            }}
            className={`flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl font-medium transition cursor-pointer ${
              activeTab === 'provider'
                ? 'bg-white dark:bg-zinc-900 text-[#141413] dark:text-white shadow-2xs'
                : 'text-[#5b5950] dark:text-zinc-400 hover:text-[#141413] dark:hover:text-white'
            }`}
            id="settings-tab-provider"
          >
            <Bot className="size-3.5 text-[#c96442]" />
            <span className="truncate">Nhà cung cấp AI</span>
            {!hasConfiguredLLM && (
              <span className="w-1.5 h-1.5 rounded-full bg-[#c96442] animate-pulse" />
            )}
          </button>

          <button
            type="button"
            onClick={() => {
              setActiveTab('preferences');
              setStatusMsg(null);
            }}
            className={`flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl font-medium transition cursor-pointer ${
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
            className={`flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl font-medium transition cursor-pointer ${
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
            className={`flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl font-medium transition cursor-pointer ${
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
              className={`flex items-center justify-center gap-1.5 py-2 px-3 rounded-xl font-medium transition cursor-pointer ${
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

          {/* TAB 0: AI PROVIDER & MODEL */}
          {activeTab === 'provider' && (
            <form onSubmit={handleSaveProviderConfig} className="space-y-5">
              <div className="p-4 rounded-xl bg-white dark:bg-zinc-950 border border-[#E5E0D6] dark:border-zinc-800 space-y-1.5 shadow-2xs">
                <div className="flex items-center gap-2">
                  <Bot className="size-4 text-[#c96442]" />
                  <h3 className="text-sm font-semibold text-[#141413] dark:text-white">
                    LLM Provider &amp; Model Configuration
                  </h3>
                </div>
              </div>

              {/* List of Configured Providers */}
              {configuredProviders.length > 0 && (
                <div className="space-y-2 p-3.5 rounded-xl bg-[#FAF9F5] dark:bg-zinc-900 border border-[#E5E0D6] dark:border-zinc-800">
                  <div className="flex items-center justify-between">
                    <span className="text-xs font-semibold text-[#141413] dark:text-zinc-200 flex items-center gap-1.5">
                      <Sparkles className="size-3.5 text-[#2c6e49] dark:text-emerald-400" />
                      <span>Nhà cung cấp đã liên kết ({configuredProviders.length}):</span>
                    </span>
                    <span className="text-[10px] text-[#8a8780] dark:text-zinc-500">Chuyển đổi hoặc quản lý</span>
                  </div>

                  <div className="space-y-2 pt-1">
                    {configuredProviders.map((cp) => (
                      <div
                        key={cp.id || cp.provider}
                        className={`p-2.5 rounded-xl border transition flex items-center justify-between gap-3 ${
                          cp.is_active
                            ? 'bg-emerald-50/70 dark:bg-emerald-950/30 border-emerald-300 dark:border-emerald-800'
                            : 'bg-white dark:bg-zinc-950 border-[#E5E0D6] dark:border-zinc-800'
                        }`}
                      >
                        <div className="min-w-0 flex items-center gap-2.5">
                          <div
                            className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 ${
                              cp.is_active
                                ? 'bg-[#2c6e49] text-white'
                                : 'bg-[#F5F4ED] dark:bg-zinc-800 text-[#5b5950] dark:text-zinc-400'
                            }`}
                          >
                            <Bot className="size-3.5" />
                          </div>
                          <div className="min-w-0">
                            <div className="flex items-center gap-2">
                              <span className="text-xs font-semibold text-[#141413] dark:text-white truncate">
                                {cp.provider_name || cp.provider}
                              </span>
                              {cp.is_active ? (
                                <span className="px-1.5 py-0.2 rounded-full text-[9px] font-semibold bg-[#2c6e49] text-white">
                                  Đang dùng
                                </span>
                              ) : (
                                <span className="px-1.5 py-0.2 rounded-full text-[9px] font-mono text-[#8a8780] bg-[#F5F4ED] dark:bg-zinc-800">
                                  Đã lưu
                                </span>
                              )}
                            </div>
                            <div className="text-[10.5px] text-[#5b5950] dark:text-zinc-400 truncate mt-0.5 flex items-center gap-1.5 font-mono">
                              <span className="text-[#c96442] font-semibold">{cp.model}</span>
                              <span>•</span>
                              <span className="text-[#8a8780] truncate">{cp.api_key_masked || 'Local / No key'}</span>
                            </div>
                          </div>
                        </div>

                        <div className="flex items-center gap-1.5 shrink-0">
                          {!cp.is_active && (
                            <button
                              type="button"
                              onClick={() => handleActivateProvider(cp.provider)}
                              className="px-2 py-1 rounded-lg text-xs font-medium bg-[#2c6e49] text-white hover:bg-[#245a3c] transition cursor-pointer"
                            >
                              Kích hoạt
                            </button>
                          )}
                          <button
                            type="button"
                            onClick={() => {
                              setSelectedProvider(cp.provider);
                              setProviderHost(cp.host);
                              setSavedMaskedKey(cp.api_key_masked);
                              setHasSavedKey(cp.has_api_key);
                              setSelectedModel(cp.model);
                              setFetchedModels(cp.models_cache || []);
                            }}
                            className="px-2 py-1 rounded-lg text-xs font-medium text-[#5b5950] dark:text-zinc-400 hover:text-[#141413] dark:hover:text-white border border-[#E5E0D6] dark:border-zinc-800 bg-white dark:bg-zinc-950 transition cursor-pointer"
                          >
                            Sửa
                          </button>
                          <button
                            type="button"
                            onClick={() => handleDeleteProvider(cp.provider)}
                            className="p-1 rounded-lg text-red-500 hover:bg-red-50 dark:hover:bg-red-950/30 transition cursor-pointer"
                            title="Xóa nhà cung cấp này"
                          >
                            <Trash2 className="size-3.5" />
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Provider Dropdown Selection */}
              <div className="space-y-2 relative" ref={providerDropdownRef}>
                <label className="text-xs font-semibold text-[#141413] dark:text-zinc-200 flex items-center justify-between">
                  <span className="flex items-center gap-1.5">
                    <Cpu className="size-3.5 text-[#c96442]" />
                    <span>1. Chọn Nhà cung cấp AI:</span>
                  </span>
                  <span className="text-[10px] font-mono text-[#8a8780] dark:text-zinc-500">
                    {supportedProviders.length} nhà cung cấp từ database
                  </span>
                </label>

                {/* Dropdown Toggle Button */}
                <div className="relative">
                  <button
                    type="button"
                    onClick={() => {
                      setIsProviderDropdownOpen((prev) => !prev);
                      setProviderSearchQuery('');
                    }}
                    className={`w-full flex items-center justify-between gap-3 p-3 rounded-xl border bg-white dark:bg-zinc-950 text-left transition cursor-pointer ${
                      isProviderDropdownOpen
                        ? 'border-[#c96442] ring-2 ring-[#c96442]/20 shadow-xs'
                        : 'border-[#E5E0D6] dark:border-zinc-800 hover:border-[#c96442]/60'
                    }`}
                  >
                    <div className="flex items-center gap-3 min-w-0">
                      <div className="w-8 h-8 rounded-lg bg-[#FAF9F5] dark:bg-zinc-900 border border-[#E5E0D6] dark:border-zinc-800 flex items-center justify-center shrink-0 text-[#c96442]">
                        <Bot className="size-4" />
                      </div>
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <span className="font-semibold text-xs text-[#141413] dark:text-white truncate">
                            {currentProviderMeta?.name || selectedProvider}
                          </span>
                          <span
                            className={`px-1.5 py-0.5 rounded text-[10px] font-mono ${
                              currentProviderMeta?.requires_api_key
                                ? 'bg-amber-50 dark:bg-amber-950/40 text-amber-700 dark:text-amber-400 border border-amber-200 dark:border-amber-800'
                                : 'bg-emerald-50 dark:bg-emerald-950/40 text-emerald-700 dark:text-emerald-400 border border-emerald-200 dark:border-emerald-800'
                            }`}
                          >
                            {currentProviderMeta?.requires_api_key ? 'Cần API Key' : 'Local / Không cần key'}
                          </span>
                        </div>
                        <p className="text-[11px] text-[#8a8780] dark:text-zinc-400 truncate mt-0.5">
                          {currentProviderMeta?.description || 'Bấm để chọn nhà cung cấp...'}
                        </p>
                      </div>
                    </div>
                    <ChevronDown
                      className={`size-4 text-[#8a8780] shrink-0 transition-transform duration-200 ${
                        isProviderDropdownOpen ? 'rotate-180 text-[#c96442]' : ''
                      }`}
                    />
                  </button>

                  {/* Dropdown Menu (Sổ xuống) */}
                  {isProviderDropdownOpen && (
                    <div className="absolute z-50 left-0 right-0 mt-1.5 bg-white dark:bg-zinc-950 border border-[#E5E0D6] dark:border-zinc-800 rounded-2xl shadow-xl overflow-hidden animate-in fade-in-0 zoom-in-95 duration-150">
                      {/* Search bar inside dropdown */}
                      {supportedProviders.length > 5 && (
                        <div className="p-2 border-b border-[#E5E0D6] dark:border-zinc-800 bg-[#FAF9F5] dark:bg-zinc-900">
                          <div className="relative">
                            <Search className="size-3.5 absolute left-2.5 top-1/2 -translate-y-1/2 text-[#8a8780]" />
                            <input
                              type="text"
                              value={providerSearchQuery}
                              onChange={(e) => setProviderSearchQuery(e.target.value)}
                              placeholder="Tìm kiếm nhà cung cấp..."
                              className="w-full bg-white dark:bg-zinc-950 border border-[#DCD4C2] dark:border-zinc-700 rounded-lg pl-8 pr-3 py-1.5 text-xs text-[#141413] dark:text-white placeholder-[#8a8780] focus:outline-none focus:border-[#c96442]"
                              autoFocus
                            />
                          </div>
                        </div>
                      )}

                      {/* Providers List */}
                      <div className="max-h-60 overflow-y-auto p-1.5 space-y-1">
                        {supportedProviders
                          .filter((p) => {
                            if (!providerSearchQuery.trim()) return true;
                            const q = providerSearchQuery.toLowerCase();
                            return (
                              p.name.toLowerCase().includes(q) ||
                              p.id.toLowerCase().includes(q) ||
                              (p.description || '').toLowerCase().includes(q)
                            );
                          })
                          .map((p) => {
                            const isSelected = selectedProvider === p.id;
                            return (
                              <button
                                key={p.id}
                                type="button"
                                onClick={() => {
                                  handleProviderSelectChange(p.id);
                                  setIsProviderDropdownOpen(false);
                                }}
                                className={`w-full flex items-center justify-between gap-3 p-2.5 rounded-xl text-left transition cursor-pointer ${
                                  isSelected
                                    ? 'bg-[#FAF9F5] dark:bg-zinc-900 text-[#141413] dark:text-white font-medium border border-[#c96442]/30'
                                    : 'hover:bg-[#FAF9F5]/70 dark:hover:bg-zinc-900/60 text-[#3d3a35] dark:text-zinc-300 border border-transparent'
                                }`}
                              >
                                <div className="flex items-center gap-2.5 min-w-0">
                                  <div
                                    className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 ${
                                      isSelected
                                        ? 'bg-[#c96442] text-white'
                                        : 'bg-[#F5F4ED] dark:bg-zinc-800 text-[#5b5950] dark:text-zinc-400'
                                    }`}
                                  >
                                    <Bot className="size-3.5" />
                                  </div>
                                  <div className="min-w-0">
                                    <div className="flex items-center gap-2">
                                      <span className="text-xs font-semibold">{p.name}</span>
                                      <span
                                        className={`px-1.5 py-0.5 rounded text-[9px] font-mono ${
                                          p.requires_api_key
                                            ? 'bg-amber-100/70 text-amber-800 dark:bg-amber-950 dark:text-amber-400'
                                            : 'bg-emerald-100/70 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-400'
                                        }`}
                                      >
                                        {p.requires_api_key ? 'Cần Key' : 'Không cần key'}
                                      </span>
                                    </div>
                                    {p.description && (
                                      <p className="text-[10.5px] text-[#8a8780] dark:text-zinc-400 truncate mt-0.5">
                                        {p.description}
                                      </p>
                                    )}
                                  </div>
                                </div>
                                {isSelected && (
                                  <Check className="size-4 text-[#c96442] shrink-0" />
                                )}
                              </button>
                            );
                          })}
                      </div>
                    </div>
                  )}
                </div>
              </div>

              {/* Host & API Key */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {/* Host */}
                <div className="space-y-1.5">
                  <label className="text-xs font-semibold text-[#141413] dark:text-zinc-200 flex items-center justify-between">
                    <span className="flex items-center gap-1.5">
                      <Server className="size-3.5 text-[#c96442]" />
                      <span>Endpoint / Base URL:</span>
                    </span>
                    {currentProviderMeta && providerHost !== currentProviderMeta.default_host && (
                      <button
                        type="button"
                        onClick={() => setProviderHost(currentProviderMeta.default_host)}
                        className="text-[11px] text-[#c96442] hover:underline cursor-pointer"
                      >
                        Mặc định
                      </button>
                    )}
                  </label>
                  <input
                    type="text"
                    value={providerHost}
                    onChange={(e) => setProviderHost(e.target.value)}
                    placeholder={currentProviderMeta?.default_host || 'https://...'}
                    className="w-full bg-white dark:bg-zinc-950 border border-[#E5E0D6] dark:border-zinc-700 focus:border-[#c96442] rounded-xl px-3 py-2 text-xs font-mono text-[#141413] dark:text-white focus:outline-none transition"
                  />
                </div>

                {/* API Key */}
                <div className="space-y-1.5">
                  <label className="text-xs font-semibold text-[#141413] dark:text-zinc-200 flex items-center justify-between">
                    <span>
                      API Key: {currentProviderMeta?.requires_api_key ? <span className="text-[#b53333]">*</span> : <span className="text-[#8a8780] text-[10px]">(Tùy chọn)</span>}
                    </span>
                    {hasSavedKey && savedMaskedKey && (
                      <span className="text-[11px] font-mono text-[#8a8780]">
                        Đã lưu: {savedMaskedKey}
                      </span>
                    )}
                  </label>
                  <div className="relative">
                    <input
                      type={showApiKey ? 'text' : 'password'}
                      value={providerApiKey}
                      onChange={(e) => setProviderApiKey(e.target.value)}
                      placeholder={hasSavedKey ? '(Giữ nguyên API Key đã lưu)' : (currentProviderMeta?.key_prefix_hint || 'Nhập API Key...')}
                      className="w-full bg-white dark:bg-zinc-950 border border-[#E5E0D6] dark:border-zinc-700 focus:border-[#c96442] rounded-xl pl-3 pr-9 py-2 text-xs font-mono text-[#141413] dark:text-white focus:outline-none transition"
                    />
                    <button
                      type="button"
                      onClick={() => setShowApiKey(!showApiKey)}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-[#8a8780] hover:text-[#141413] dark:hover:text-white cursor-pointer"
                    >
                      {showApiKey ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                    </button>
                  </div>
                </div>
              </div>

              {/* Fetch Models & Model Selection */}
              <div className="p-4 rounded-xl bg-white dark:bg-zinc-950 border border-[#E5E0D6] dark:border-zinc-800 space-y-3 shadow-2xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <label className="text-xs font-semibold text-[#141413] dark:text-white flex items-center gap-1.5">
                      <Sparkles className="size-3.5 text-[#c96442]" />
                      <span>2. Danh sách Model từ Provider:</span>
                    </label>
                    <p className="text-[11px] text-[#8a8780] dark:text-zinc-400 mt-0.5">
                      Model được lấy trực tiếp từ API. Bạn không thể tự nhập tên model.
                    </p>
                  </div>

                  <button
                    type="button"
                    onClick={handleFetchModels}
                    disabled={fetchingModels || (currentProviderMeta?.requires_api_key && !providerApiKey && !hasSavedKey)}
                    className="inline-flex items-center gap-2 px-3.5 py-2 rounded-xl bg-[#c96442] hover:bg-[#b1573a] disabled:opacity-50 text-white text-xs font-medium cursor-pointer transition shadow-xs"
                  >
                    {fetchingModels ? (
                      <>
                        <Loader2 className="size-3.5 animate-spin" />
                        <span>Đang kết nối...</span>
                      </>
                    ) : (
                      <>
                        <RefreshCw className="size-3.5" />
                        <span>Kết nối &amp; Tải danh sách Models</span>
                      </>
                    )}
                  </button>
                </div>

                {/* Model Dropdown */}
                <div className="space-y-1">
                  <select
                    value={selectedModel}
                    onChange={(e) => setSelectedModel(e.target.value)}
                    disabled={fetchedModels.length === 0}
                    className="w-full bg-[#FAF9F5] dark:bg-zinc-900 border border-[#E5E0D6] dark:border-zinc-700 disabled:opacity-60 rounded-xl px-3 py-2.5 text-xs text-[#141413] dark:text-white focus:outline-none focus:border-[#c96442] transition cursor-pointer"
                  >
                    {fetchedModels.length === 0 ? (
                      <option value="">
                        {fetchingModels
                          ? 'Đang tải danh sách model...'
                          : 'Vui lòng bấm "Kết nối & Tải danh sách Models" ở trên để chọn model'}
                      </option>
                    ) : (
                      fetchedModels.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.name || m.id} {m.supports_vision ? '👁️' : ''} {m.supports_thinking ? '🧠' : ''}
                        </option>
                      ))
                    )}
                  </select>
                  {selectedModel && (
                    <p className="text-[11px] text-[#2c6e49] dark:text-emerald-400 flex items-center gap-1 mt-1 font-mono">
                      <Check className="size-3" />
                      <span>Model đã chọn: <strong>{selectedModel}</strong></span>
                    </p>
                  )}
                </div>
              </div>

              {/* Actions */}
              <div className="flex items-center justify-between pt-2 border-t border-[#E5E0D6] dark:border-zinc-800">
                <div>
                  {hasConfiguredLLM && (
                    <button
                      type="button"
                      onClick={handleResetProviderConfig}
                      className="text-xs text-[#b53333] hover:underline cursor-pointer"
                    >
                      Xóa cấu hình LLM
                    </button>
                  )}
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={onClose}
                    className="px-4 py-2 rounded-xl text-xs text-[#5b5950] dark:text-zinc-400 hover:bg-[#EAE4D3]/50 cursor-pointer"
                  >
                    Hủy
                  </button>
                  <button
                    type="submit"
                    disabled={savingProvider || !selectedModel}
                    className="inline-flex items-center gap-2 px-5 py-2 rounded-xl bg-[#c96442] hover:bg-[#b1573a] disabled:opacity-50 text-white text-xs font-medium cursor-pointer transition shadow-xs"
                  >
                    {savingProvider && <Loader2 className="size-3.5 animate-spin" />}
                    <span>Lưu cấu hình Provider &amp; Model</span>
                  </button>
                </div>
              </div>
            </form>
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
                  <h3>Đổi mật khẩu</h3>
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
