/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState } from 'react';
import {
  AlertCircle,
  Check,
  CheckCircle2,
  Eye,
  EyeOff,
  KeyRound,
  Loader2,
  RefreshCw,
  Server,
  Sliders,
} from 'lucide-react';
import { UpstreamModelItem } from '../../types';
import { saveAdminRuntimeSettings, testAdminUpstreamConnection } from '../../api';

interface AdminSettingsTabProps {
  apiBase: string;
  models: UpstreamModelItem[];
  upstreamUrl: string;
  setUpstreamUrl: (url: string) => void;
  provider: string;
  setProvider: (provider: string) => void;
  defaultModel: string;
  setDefaultModel: (modelId: string) => void;
  temperature: number;
  setTemperature: (temp: number) => void;
  hasApiKey: boolean;
  maskedApiKey: string;
  onRefresh: () => Promise<void>;
  onModelsOrKeysUpdated: () => void;
  showNotice: (msg: string) => void;
  onSyncModels: () => Promise<void>;
}

export const AdminSettingsTab: React.FC<AdminSettingsTabProps> = ({
  apiBase,
  models,
  upstreamUrl,
  setUpstreamUrl,
  provider,
  setProvider,
  defaultModel,
  setDefaultModel,
  temperature,
  setTemperature,
  hasApiKey,
  maskedApiKey,
  onRefresh,
  onModelsOrKeysUpdated,
  showNotice,
  onSyncModels,
}) => {
  const [apiKeyInput, setApiKeyInput] = useState('');
  const [showApiKey, setShowApiKey] = useState(false);
  const [clearApiKey, setClearApiKey] = useState(false);
  const [isSaving, setIsSaving] = useState(false);
  const [isTesting, setIsTesting] = useState(false);
  const [testResult, setTestResult] = useState<{ ok: boolean; message: string; modelCount?: number } | null>(null);

  const presets = [
    { label: 'Local Proxy', url: 'http://host.docker.internal:8080', provider: 'claude' },
    { label: 'Anthropic Official', url: 'https://api.anthropic.com', provider: 'claude' },
    { label: 'OpenAI Official', url: 'https://api.openai.com/v1', provider: 'openai' },
    { label: 'OpenRouter', url: 'https://openrouter.ai/api/v1', provider: 'openai' },
  ];

  const handleApplyPreset = (presetUrl: string, presetProvider: string) => {
    setUpstreamUrl(presetUrl);
    setProvider(presetProvider);
    setTestResult(null);
  };

  const handleSaveUpstreamSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    setIsSaving(true);
    setTestResult(null);

    try {
      const payload: Record<string, any> = {
        upstream_url: upstreamUrl.trim(),
        provider,
        default_model: defaultModel,
        temperature,
      };

      if (clearApiKey) {
        payload.clear_api_key = true;
      } else if (apiKeyInput.trim()) {
        payload.api_key = apiKeyInput.trim();
      }

      const res = await saveAdminRuntimeSettings(apiBase, payload);
      if (res.ok) {
        showNotice('Đã lưu cấu hình Upstream Proxy & API Key thành công!');
        setApiKeyInput('');
        setClearApiKey(false);
        await onRefresh();
        onModelsOrKeysUpdated();
      } else {
        const err = await res.json().catch(() => ({}));
        alert(err.detail || 'Không thể lưu cài đặt.');
      }
    } catch (e: any) {
      console.error('Failed saving upstream settings:', e);
      alert('Lỗi kết nối khi lưu cài đặt.');
    } finally {
      setIsSaving(false);
    }
  };

  const handleTestConnection = async () => {
    setIsTesting(true);
    setTestResult(null);
    try {
      const payload: Record<string, any> = {
        upstream_url: upstreamUrl.trim(),
        provider,
      };
      if (clearApiKey) {
        payload.clear_api_key = true;
      } else if (apiKeyInput.trim()) {
        payload.api_key = apiKeyInput.trim();
      }

      const res = await testAdminUpstreamConnection(apiBase, payload);
      const data = await res.json().catch(() => ({}));
      if (res.ok && data.ok) {
        setTestResult({
          ok: true,
          message: data.message || 'Kết nối thành công tới Upstream Proxy!',
          modelCount: data.model_count,
        });
        await onSyncModels();
      } else {
        setTestResult({
          ok: false,
          message: data.message || 'Không thể kết nối hoặc xác thực với Upstream Proxy.',
        });
      }
    } catch (err: any) {
      setTestResult({
        ok: false,
        message: `Lỗi kết nối mạng: ${err.message || String(err)}`,
      });
    } finally {
      setIsTesting(false);
    }
  };

  return (
    <form
      onSubmit={handleSaveUpstreamSettings}
      className="max-w-2xl space-y-6 bg-white p-6 sm:p-7 rounded-2xl border border-[#E5E0D6] shadow-sm text-[#141413]"
    >
      <div>
        <div className="flex items-center gap-2.5 mb-1">
          <Sliders className="size-5 text-[#c96442]" />
          <h3 className="font-serif text-lg font-medium text-[#141413]">
            Upstream LLM Proxy &amp; Global Runtime Settings
          </h3>
        </div>
        <p className="text-xs text-[#5b5950]">
          Cấu hình API Key và Proxy kết nối với mô hình AI (OpenAI, Anthropic Claude, OpenRouter, hoặc Proxy nội bộ).
        </p>
      </div>

      {/* Warning banner if no key is configured */}
      {!hasApiKey && !apiKeyInput.trim() && (
        <div className="p-4 rounded-xl bg-[#b53333]/10 border border-[#b53333]/30 flex items-start gap-3 text-xs text-[#8f2828]">
          <AlertCircle className="size-5 shrink-0 text-[#b53333] mt-0.5" />
          <div className="space-y-1">
            <div className="font-semibold text-[#b53333]">
              BẮT BUỘC: Chưa có API Key cho mô hình AI
            </div>
            <div>
              Hệ thống hiện chưa được cấu hình API Key. Người dùng sẽ <strong>không thể gửi tin nhắn chat</strong> cho đến khi Quản trị viên nhập API Key hợp lệ và bấm <strong>Lưu cài đặt</strong>.
            </div>
          </div>
        </div>
      )}

      {/* Protocol / Provider Selector */}
      <div className="space-y-2">
        <label className="block text-xs font-semibold text-[#3d3a35]">
          Giao thức LLM Provider (Protocol)
        </label>
        <div className="grid grid-cols-2 gap-3">
          <label
            onClick={() => setProvider('claude')}
            className={`flex items-center gap-2.5 p-3 rounded-xl border text-xs cursor-pointer transition ${
              provider === 'claude'
                ? 'bg-[#c96442]/10 border-[#c96442] text-[#141413] font-medium'
                : 'bg-[#FAF9F5] border-[#DCD4C2] text-[#5b5950] hover:bg-white'
            }`}
          >
            <input
              type="radio"
              name="provider"
              value="claude"
              checked={provider === 'claude'}
              onChange={() => setProvider('claude')}
              className="accent-[#c96442]"
            />
            <div>
              <div className="font-medium">Claude (Anthropic Protocol)</div>
              <div className="text-[11px] text-[#8a8780]">Hỗ trợ native Artifacts &amp; Thinking</div>
            </div>
          </label>

          <label
            onClick={() => setProvider('openai')}
            className={`flex items-center gap-2.5 p-3 rounded-xl border text-xs cursor-pointer transition ${
              provider === 'openai'
                ? 'bg-[#c96442]/10 border-[#c96442] text-[#141413] font-medium'
                : 'bg-[#FAF9F5] border-[#DCD4C2] text-[#5b5950] hover:bg-white'
            }`}
          >
            <input
              type="radio"
              name="provider"
              value="openai"
              checked={provider === 'openai'}
              onChange={() => setProvider('openai')}
              className="accent-[#c96442]"
            />
            <div>
              <div className="font-medium">OpenAI Protocol</div>
              <div className="text-[11px] text-[#8a8780]">Tương thích OpenRouter, vLLM, LiteLLM</div>
            </div>
          </label>
        </div>
      </div>

      {/* Upstream Base URL */}
      <div className="space-y-2">
        <div className="flex items-center justify-between">
          <label className="block text-xs font-semibold text-[#3d3a35]">
            Upstream Proxy Base URL
          </label>
          <div className="flex items-center gap-1.5 text-[11px] text-[#8a8780]">
            <Server className="size-3.5" />
            <span>Endpoint</span>
          </div>
        </div>
        <input
          type="text"
          required
          value={upstreamUrl}
          onChange={(e) => setUpstreamUrl(e.target.value)}
          placeholder="http://host.docker.internal:8080"
          className="w-full px-3.5 py-2.5 rounded-xl border border-[#DCD4C2] text-xs font-mono focus:border-[#c96442] focus:outline-none bg-white"
        />

        {/* Presets */}
        <div className="flex flex-wrap items-center gap-1.5 pt-1">
          <span className="text-[11px] text-[#8a8780]">Mẫu nhanh:</span>
          {presets.map((p) => (
            <button
              key={p.label}
              type="button"
              onClick={() => handleApplyPreset(p.url, p.provider)}
              className="px-2 py-1 rounded-lg text-[11px] bg-[#F5F4ED] hover:bg-[#EAE4D3] text-[#5b5950] border border-[#E5E0D6] cursor-pointer transition"
            >
              {p.label}
            </button>
          ))}
        </div>
        <p className="text-[11px] text-[#8a8780]">
          Danh sách models sẽ được truy vấn tự động từ <code className="font-mono">{upstreamUrl.replace(/\/$/, '')}/v1/models</code>.
        </p>
      </div>

      {/* LLM Provider API Key */}
      <div className="space-y-2.5 p-4 rounded-xl bg-[#FAF9F5] border border-[#E5E0D6]">
        <div className="flex items-center justify-between gap-2">
          <label className="text-xs font-semibold text-[#3d3a35] flex items-center gap-1.5">
            <KeyRound className="size-3.5 text-[#c96442]" />
            <span>Upstream LLM Provider API Key (Bắt buộc để chat)</span>
          </label>

          {/* Status badge */}
          {hasApiKey && !clearApiKey ? (
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-[#467d57]/15 text-[#2d5a3a] border border-[#467d57]/30">
              <Check className="size-3" />
              <span>Đã cấu hình: <code className="font-mono">{maskedApiKey}</code></span>
            </span>
          ) : clearApiKey ? (
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-[#c96442]/15 text-[#c96442] border border-[#c96442]/30">
              <span>Sẽ xóa key khi bấm Lưu</span>
            </span>
          ) : (
            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-medium bg-[#b53333]/15 text-[#b53333] border border-[#b53333]/30">
              <AlertCircle className="size-3" />
              <span>Chưa có API Key</span>
            </span>
          )}
        </div>

        <div className="relative">
          <input
            type={showApiKey ? 'text' : 'password'}
            disabled={clearApiKey}
            value={apiKeyInput}
            onChange={(e) => setApiKeyInput(e.target.value)}
            placeholder={
              hasApiKey
                ? 'Nhập API key mới để ghi đè (hoặc để trống nếu giữ nguyên)'
                : 'Nhập sk-ant-... hoặc sk-... hoặc Bearer Token'
            }
            className="w-full px-3.5 py-2.5 pr-20 rounded-xl border border-[#DCD4C2] text-xs font-mono disabled:bg-[#F5F4ED] disabled:text-[#8a8780] focus:border-[#c96442] focus:outline-none bg-white"
          />
          <div className="absolute right-2 top-1/2 -translate-y-1/2 flex items-center gap-1">
            <button
              type="button"
              onClick={() => setShowApiKey((v) => !v)}
              className="p-1.5 rounded-lg text-[#8a8780] hover:text-[#141413] transition cursor-pointer"
              title={showApiKey ? 'Ẩn API Key' : 'Hiện API Key'}
            >
              {showApiKey ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
            </button>
            {apiKeyInput && (
              <button
                type="button"
                onClick={() => setApiKeyInput('')}
                className="p-1 rounded-md text-[#8a8780] hover:text-[#b53333] text-[11px]"
              >
                ✕
              </button>
            )}
          </div>
        </div>

        <div className="flex items-center justify-between text-[11px] text-[#5b5950]">
          <span>
            API Key này được lưu an toàn trên server để gửi kèm header <code className="font-mono">Authorization: Bearer</code> khi gọi mô hình.
          </span>
          {hasApiKey && (
            <button
              type="button"
              onClick={() => {
                setClearApiKey((v) => !v);
                setApiKeyInput('');
              }}
              className="text-[#b53333] hover:underline font-medium cursor-pointer shrink-0 ml-2"
            >
              {clearApiKey ? 'Hủy xóa key' : 'Xóa API Key'}
            </button>
          )}
        </div>
      </div>

      {/* Global Default Model */}
      <div className="space-y-1.5">
        <label className="block text-xs font-semibold text-[#3d3a35]">Global Default Model</label>
        <select
          value={defaultModel}
          onChange={(e) => setDefaultModel(e.target.value)}
          className="w-full px-3.5 py-2.5 rounded-xl border border-[#DCD4C2] text-xs bg-white font-mono focus:border-[#c96442] focus:outline-none"
        >
          {models.map((m) => (
            <option key={m.id} value={m.id}>
              {m.display_name || m.name} ({m.id})
            </option>
          ))}
        </select>
        <p className="text-[11px] text-[#8a8780]">
          Model mặc định sẽ được chọn khi người dùng mới bắt đầu cuộc trò chuyện.
        </p>
      </div>

      {/* Default Sampling Temperature */}
      <div className="space-y-1.5">
        <div className="flex items-center justify-between text-xs">
          <label className="font-semibold text-[#3d3a35]">
            Default Sampling Temperature: <span className="font-mono text-[#c96442]">{temperature.toFixed(1)}</span>
          </label>
          <span className="text-[#8a8780] text-[11px]">
            {temperature <= 0.3 ? 'Chính xác / Code' : temperature <= 0.7 ? 'Cân bằng' : 'Sáng tạo'}
          </span>
        </div>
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

      {/* Inline Test Result Box */}
      {testResult && (
        <div
          className={`p-3.5 rounded-xl border text-xs flex items-start gap-2.5 ${
            testResult.ok
              ? 'bg-[#467d57]/10 border-[#467d57]/30 text-[#2d5a3a]'
              : 'bg-[#b53333]/10 border-[#b53333]/30 text-[#8f2828]'
          }`}
        >
          {testResult.ok ? (
            <CheckCircle2 className="size-4 shrink-0 text-[#2d5a3a] mt-0.5" />
          ) : (
            <AlertCircle className="size-4 shrink-0 text-[#b53333] mt-0.5" />
          )}
          <div className="flex-1">
            <div className="font-semibold">{testResult.ok ? 'Thành công' : 'Lỗi kết nối'}</div>
            <div>{testResult.message}</div>
          </div>
        </div>
      )}

      {/* Buttons */}
      <div className="flex flex-wrap items-center justify-between gap-3 pt-3 border-t border-[#E5E0D6]">
        <button
          type="button"
          onClick={handleTestConnection}
          disabled={isTesting || isSaving}
          className="inline-flex items-center gap-1.5 px-4 py-2.5 rounded-xl border border-[#DCD4C2] hover:bg-[#F5F4ED] text-[#141413] text-xs font-medium cursor-pointer transition disabled:opacity-50"
        >
          {isTesting ? <Loader2 className="size-3.5 animate-spin" /> : <RefreshCw className="size-3.5" />}
          <span>Kiểm tra kết nối &amp; Đồng bộ Models</span>
        </button>

        <button
          type="submit"
          disabled={isSaving}
          className="inline-flex items-center gap-1.5 px-6 py-2.5 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-xs font-medium cursor-pointer transition disabled:opacity-50"
        >
          {isSaving ? <Loader2 className="size-3.5 animate-spin" /> : <Check className="size-3.5" />}
          <span>Lưu cài đặt</span>
        </button>
      </div>
    </form>
  );
};
