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
  RefreshCw,
  Check,
  Loader2,
  Users,
} from 'lucide-react';
import { ApiKeyAdminItem, UpstreamModelItem, UserAdminItem } from '../types';
import {
  AdminOverviewStats,
  fetchAllAdminConsoleData,
  syncAdminModels,
} from '../api';
import {
  AdminUsersTab,
  AdminApiKeysTab,
  AdminModelsTab,
  AdminSettingsTab,
  AdminOverviewTab,
} from './admin';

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
  const [tools, setTools] = useState<any[]>([]);
  const [skills, setSkills] = useState<any[]>([]);
  const [overview, setOverview] = useState<AdminOverviewStats | null>(null);
  const [upstreamUrl, setUpstreamUrl] = useState('http://host.docker.internal:8080');
  const [provider, setProvider] = useState('claude');
  const [defaultModel, setDefaultModel] = useState('');
  const [temperature, setTemperature] = useState(0.7);
  const [hasApiKey, setHasApiKey] = useState(false);
  const [maskedApiKey, setMaskedApiKey] = useState('');

  const [isLoading, setIsLoading] = useState(false);
  const [isSyncing, setIsSyncing] = useState(false);
  const [statusBanner, setStatusBanner] = useState<string | null>(null);

  const fetchAllAdminData = async () => {
    setIsLoading(true);
    try {
      const data = await fetchAllAdminConsoleData(apiBase);
      setUsers(data.users);
      setApiKeys(data.apiKeys);
      setModels(data.models);
      setTools(data.tools || []);
      setSkills(data.skills || []);
      setOverview(data.overview);
      if (data.settings) {
        setUpstreamUrl(data.settings.upstream_url || 'http://host.docker.internal:8080');
        setProvider(data.settings.provider || 'claude');
        setDefaultModel(data.settings.default_model || (data.models && data.models[0]?.id) || '');
        setTemperature(data.settings.temperature ?? 0.7);
        setHasApiKey(Boolean(data.settings.has_api_key));
        setMaskedApiKey(data.settings.api_key_masked || '');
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
      const data = await syncAdminModels(apiBase);
      if (data.status === 'fail') {
        showNotice(`Thất bại: ${data.message || 'Không tìm thấy model nào từ upstream proxy. Không có fallback.'}`);
        return;
      }
      setModels(data.models || []);
      showNotice(`Đã đồng bộ ${data.synced_count ?? data.models?.length ?? 0} models trực tiếp từ ${data.upstream_url || upstreamUrl}/v1/models!`);
      onModelsOrKeysUpdated();
      fetchAllAdminData();
    } catch (e: any) {
      console.error('Model sync failed:', e);
      showNotice(`Lỗi đồng bộ: ${e.message || 'Không thể đồng bộ models từ upstream proxy'}`);
    } finally {
      setIsSyncing(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-xs p-4">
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
                Quản lý Users, Phân quyền Tools & Skills, Upstream LLM Provider API Key & Model Gateway
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleSyncModelsFromProxy}
              disabled={isSyncing}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-[#EAE4D3] hover:bg-[#DCD4C2] text-xs font-medium text-[#141413] transition cursor-pointer"
              title="Fetch live models from upstream provider"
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
            { id: 'users', label: `Users & Phân quyền (${users.length})`, Icon: Users },
            { id: 'api-keys', label: `Client API Keys (${apiKeys.length})`, Icon: KeyRound },
            { id: 'models', label: `Upstream Models (${models.length})`, Icon: Cpu },
            { id: 'settings', label: 'Cấu hình LLM & API Key', Icon: Sliders },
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
            <AdminUsersTab
              apiBase={apiBase}
              users={users}
              models={models}
              tools={tools}
              skills={skills}
              onRefresh={fetchAllAdminData}
              onModelsOrKeysUpdated={onModelsOrKeysUpdated}
              showNotice={showNotice}
            />
          ) : activeTab === 'api-keys' ? (
            <AdminApiKeysTab
              apiBase={apiBase}
              apiKeys={apiKeys}
              models={models}
              onRefresh={fetchAllAdminData}
              onModelsOrKeysUpdated={onModelsOrKeysUpdated}
              showNotice={showNotice}
              onSwitchActiveApiKey={onSwitchActiveApiKey}
              onCloseModal={onClose}
            />
          ) : activeTab === 'models' ? (
            <AdminModelsTab
              apiBase={apiBase}
              models={models}
              upstreamUrl={upstreamUrl}
              isSyncing={isSyncing}
              onSyncModels={handleSyncModelsFromProxy}
              onRefresh={fetchAllAdminData}
              onModelsOrKeysUpdated={onModelsOrKeysUpdated}
            />
          ) : activeTab === 'settings' ? (
            <AdminSettingsTab
              apiBase={apiBase}
              models={models}
              upstreamUrl={upstreamUrl}
              setUpstreamUrl={setUpstreamUrl}
              provider={provider}
              setProvider={setProvider}
              defaultModel={defaultModel}
              setDefaultModel={setDefaultModel}
              temperature={temperature}
              setTemperature={setTemperature}
              hasApiKey={hasApiKey}
              maskedApiKey={maskedApiKey}
              onRefresh={fetchAllAdminData}
              onModelsOrKeysUpdated={onModelsOrKeysUpdated}
              showNotice={showNotice}
              onSyncModels={handleSyncModelsFromProxy}
            />
          ) : (
            <AdminOverviewTab
              overview={overview}
              apiKeys={apiKeys}
              models={models}
            />
          )}
        </div>
      </div>
    </div>
  );
}
