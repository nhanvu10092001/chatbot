/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState } from 'react';
import {
  Check,
  CheckSquare,
  Copy,
  Edit3,
  LogIn,
  Plus,
  Square as SquareIcon,
  Trash2,
} from 'lucide-react';
import { ApiKeyAdminItem, UpstreamModelItem } from '../../types';
import { createAdminApiKey, deleteAdminApiKey, updateAdminApiKey } from '../../api';

interface AdminApiKeysTabProps {
  apiBase: string;
  apiKeys: ApiKeyAdminItem[];
  models: UpstreamModelItem[];
  onRefresh: () => Promise<void>;
  onModelsOrKeysUpdated: () => void;
  onSwitchActiveApiKey?: (apiKey: string) => void;
  onCloseModal: () => void;
  showNotice: (msg: string) => void;
}

export const AdminApiKeysTab: React.FC<AdminApiKeysTabProps> = ({
  apiBase,
  apiKeys,
  models,
  onRefresh,
  onModelsOrKeysUpdated,
  onSwitchActiveApiKey,
  onCloseModal,
  showNotice,
}) => {
  const [copiedKeyId, setCopiedKeyId] = useState<string | null>(null);
  const [isKeyFormOpen, setIsKeyFormOpen] = useState(false);
  const [editingKeyId, setEditingKeyId] = useState<string | null>(null);
  const [keyName, setKeyName] = useState('');
  const [keyRole, setKeyRole] = useState<'user' | 'admin'>('user');
  const [customKeyValue, setCustomKeyValue] = useState('');
  const [grantAllModels, setGrantAllModels] = useState(false);
  const [selectedModelIds, setSelectedModelIds] = useState<string[]>([]);
  const [keyDefaultModel, setKeyDefaultModel] = useState('claude-sonnet-4-6');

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
      const next = prev.includes(modelId)
        ? prev.filter((id) => id !== modelId)
        : [...prev, modelId];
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
        const res = await updateAdminApiKey(apiBase, editingKeyId, {
          name: keyName.trim(),
          role: keyRole,
          allowed_models: allowed,
          default_model: effectiveDefault,
        });
        if (res.ok) {
          showNotice(`Đã cập nhật phân quyền model cho API Key "${keyName}"!`);
        }
      } else {
        const res = await createAdminApiKey(apiBase, {
          name: keyName.trim(),
          role: keyRole,
          allowed_models: allowed,
          default_model: effectiveDefault,
          custom_key: customKeyValue.trim() || undefined,
        });
        if (!res.ok) {
          const err = await res.json().catch(() => ({}));
          alert(err.detail || 'Không thể tạo API Key');
          return;
        }
        showNotice(`Đã tạo API Key "${keyName}" thành công!`);
      }
      setIsKeyFormOpen(false);
      await onRefresh();
      onModelsOrKeysUpdated();
    } catch (e) {
      console.error('Failed saving API key:', e);
    }
  };

  const handleToggleKeyActive = async (item: ApiKeyAdminItem) => {
    await updateAdminApiKey(apiBase, item.id, { is_active: !item.is_active });
    await onRefresh();
    onModelsOrKeysUpdated();
  };

  const handleDeleteKey = async (id: string) => {
    await deleteAdminApiKey(apiBase, id);
    await onRefresh();
    onModelsOrKeysUpdated();
  };

  const copyKey = (id: string, val: string) => {
    navigator.clipboard.writeText(val);
    setCopiedKeyId(id);
    setTimeout(() => setCopiedKeyId(null), 1800);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 bg-[#F5F4ED] p-4 rounded-2xl border border-[#E5E0D6]">
        <div>
          <h3 className="text-sm font-medium text-[#141413]">
            API Keys &amp; Per-Key Model Entitlements
          </h3>
          <p className="text-xs text-[#5b5950]">
            Assign specific models from <code className="font-mono">host.docker.internal:8080/v1/models</code> to each API key.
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
              <label className="block text-xs font-medium text-[#3d3a35] mb-1">Role</label>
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

          <div className="space-y-2.5 pt-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label className="text-xs font-medium text-[#141413]">
                Authorized Models from <code className="font-mono">host.docker.internal:8080/v1/models</code>:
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

      <div className="space-y-3">
        {apiKeys.map((item) => (
          <div
            key={item.id}
            className="p-4 rounded-2xl bg-white border border-[#E5E0D6] shadow-2xs flex flex-col gap-3"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2.5">
                <span className="font-serif text-base font-medium text-[#141413]">{item.name}</span>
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
                      onCloseModal();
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

            <div className="flex flex-wrap items-center justify-between gap-2 bg-[#F5F4ED] px-3 py-2 rounded-xl border border-[#E5E0D6]">
              <div className="flex items-center gap-2 min-w-0">
                <code className="font-mono text-xs text-[#141413] truncate">{item.key_value}</code>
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
                Default: <strong className="text-[#3d3a35]">{item.default_model || 'auto'}</strong> •
                Requests: {item.usage_count || 0}
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] font-medium text-[#5b5950] mr-1">Allowed Models:</span>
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
  );
};
