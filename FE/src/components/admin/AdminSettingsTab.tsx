/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React from 'react';
import { UpstreamModelItem } from '../../types';
import { saveAdminRuntimeSettings } from '../../api';

interface AdminSettingsTabProps {
  apiBase: string;
  models: UpstreamModelItem[];
  upstreamUrl: string;
  setUpstreamUrl: (url: string) => void;
  defaultModel: string;
  setDefaultModel: (modelId: string) => void;
  temperature: number;
  setTemperature: (temp: number) => void;
  onModelsOrKeysUpdated: () => void;
  showNotice: (msg: string) => void;
}

export const AdminSettingsTab: React.FC<AdminSettingsTabProps> = ({
  apiBase,
  models,
  upstreamUrl,
  setUpstreamUrl,
  defaultModel,
  setDefaultModel,
  temperature,
  setTemperature,
  onModelsOrKeysUpdated,
  showNotice,
}) => {
  const handleSaveUpstreamSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    const res = await saveAdminRuntimeSettings(apiBase, {
      upstream_url: upstreamUrl,
      default_model: defaultModel,
      temperature,
    });
    if (res.ok) {
      showNotice('Đã lưu cấu hình Upstream Proxy & Runtime thành công!');
      onModelsOrKeysUpdated();
    }
  };

  return (
    <form
      onSubmit={handleSaveUpstreamSettings}
      className="max-w-xl space-y-5 bg-white p-6 rounded-2xl border border-[#E5E0D6]"
    >
      <h3 className="font-serif text-base font-medium text-[#141413]">
        Upstream LLM Proxy &amp; Global Runtime Settings
      </h3>

      <div className="space-y-1.5">
        <label className="block text-xs font-medium text-[#3d3a35]">Upstream Proxy Base URL</label>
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
        <label className="block text-xs font-medium text-[#3d3a35]">Global Default Model</label>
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
  );
};
