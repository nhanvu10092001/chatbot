/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React from 'react';
import { Brain, RefreshCw } from 'lucide-react';
import { UpstreamModelItem } from '../../types';
import { updateAdminModel } from '../../api';

interface AdminModelsTabProps {
  apiBase: string;
  models: UpstreamModelItem[];
  upstreamUrl: string;
  isSyncing: boolean;
  onSyncModels: () => Promise<void>;
  onRefresh: () => Promise<void>;
  onModelsOrKeysUpdated: () => void;
}

export const AdminModelsTab: React.FC<AdminModelsTabProps> = ({
  apiBase,
  models,
  upstreamUrl,
  isSyncing,
  onSyncModels,
  onRefresh,
  onModelsOrKeysUpdated,
}) => {
  const handleUpdateModelFlag = async (
    modelId: string,
    patch: Partial<{ is_enabled: boolean; supports_thinking: boolean; display_name: string }>
  ) => {
    await updateAdminModel(apiBase, modelId, patch);
    await onRefresh();
    onModelsOrKeysUpdated();
  };

  return (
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
          onClick={onSyncModels}
          disabled={isSyncing}
          className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#c96442] hover:bg-[#b1573a] text-white text-xs font-medium cursor-pointer"
        >
          <RefreshCw className={`size-3.5 ${isSyncing ? 'animate-spin' : ''}`} />
          <span>Sync from host.docker.internal:8080</span>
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
  );
};
