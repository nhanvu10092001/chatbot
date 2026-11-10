/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 *
 * User-Managed Model Context Protocol (MCP) Servers Management Tab.
 */

import React, { useState, useEffect, useCallback } from 'react';
import {
  Server,
  Plus,
  RefreshCw,
  Trash2,
  Edit2,
  CheckCircle2,
  AlertCircle,
  ChevronDown,
  ChevronUp,
  Plug,
  ExternalLink,
  Copy,
  Check,
  Code2,
  Wrench,
  Loader2,
  X,
} from 'lucide-react';
import { UserMCPServerItem, MCPToolItem } from '../../types';
import {
  fetchUserMCPServers,
  createMCPServer,
  updateMCPServer,
  deleteMCPServer,
  syncMCPServer,
  toggleMCPServer,
  toggleMCPTool,
  testMCPServerConnection,
  TestMCPConnectionResult,
} from '../../api/mcpApi';

interface MCPServersTabProps {
  apiBase: string;
  onToolsUpdated?: () => void;
  userRole?: string;
}

export const MCPServersTab: React.FC<MCPServersTabProps> = ({
  apiBase,
  onToolsUpdated,
  userRole = 'user',
}) => {
  const [servers, setServers] = useState<UserMCPServerItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [syncingServerId, setSyncingServerId] = useState<string | null>(null);
  const [expandedServerIds, setExpandedServerIds] = useState<Record<string, boolean>>({});
  const [copiedId, setCopiedId] = useState<string | null>(null);

  // Modal / Form state for Add or Edit
  const [isModalOpen, setIsModalOpen] = useState(false);
  const [editingServer, setEditingServer] = useState<UserMCPServerItem | null>(null);
  const [formData, setFormData] = useState({
    name: '',
    description: '',
    transport_type: 'sse',
    url: '',
    command: '',
    argsStr: '',
    headers: [{ key: '', value: '' }],
  });
  const [testResult, setTestResult] = useState<TestMCPConnectionResult | null>(null);
  const [isTesting, setIsTesting] = useState(false);
  const [isSaving, setIsSaving] = useState(false);

  // Load user servers
  const loadServers = useCallback(async () => {
    try {
      setLoading(true);
      setErrorMsg(null);
      const data = await fetchUserMCPServers(apiBase);
      setServers(data);
    } catch (err: any) {
      setErrorMsg(err.message || 'Không thể tải danh sách máy chủ MCP.');
    } finally {
      setLoading(false);
    }
  }, [apiBase]);

  useEffect(() => {
    loadServers();
  }, [loadServers]);

  // Open Add modal
  const handleOpenAddModal = () => {
    setEditingServer(null);
    setFormData({
      name: '',
      description: '',
      transport_type: 'sse',
      url: '',
      command: '',
      argsStr: '',
      headers: [{ key: '', value: '' }],
    });
    setTestResult(null);
    setIsModalOpen(true);
  };

  // Open Edit modal
  const handleOpenEditModal = (server: UserMCPServerItem) => {
    setEditingServer(server);
    const headerRows = Object.entries(server.headers || {}).map(([key, value]) => ({
      key,
      value,
    }));
    setFormData({
      name: server.name,
      description: server.description || '',
      transport_type: server.transport_type,
      url: server.url || '',
      command: server.command || '',
      argsStr: (server.args || []).join(' '),
      headers: headerRows.length > 0 ? headerRows : [{ key: '', value: '' }],
    });
    setTestResult(null);
    setIsModalOpen(true);
  };

  // Toggle server active/inactive
  const handleToggleServer = async (server: UserMCPServerItem) => {
    try {
      const nextActive = !server.is_active;
      const updated = await toggleMCPServer(apiBase, server.id, nextActive);
      setServers((prev) => prev.map((s) => (s.id === updated.id ? updated : s)));
      setSuccessMsg(
        `Đã ${nextActive ? 'bật' : 'tắt'} máy chủ MCP "${server.name}".`,
      );
      if (onToolsUpdated) onToolsUpdated();
    } catch (err: any) {
      setErrorMsg(err.message || 'Lỗi khi chuyển trạng thái máy chủ.');
    }
  };

  // Toggle individual tool
  const handleToggleTool = async (
    server: UserMCPServerItem,
    toolName: string,
    currentEnabled: boolean,
  ) => {
    try {
      const updated = await toggleMCPTool(apiBase, server.id, toolName, !currentEnabled);
      setServers((prev) => prev.map((s) => (s.id === updated.id ? updated : s)));
      if (onToolsUpdated) onToolsUpdated();
    } catch (err: any) {
      setErrorMsg(err.message || 'Lỗi khi bật/tắt tool.');
    }
  };

  // Sync / Refresh server tools
  const handleSyncServer = async (serverId: string) => {
    try {
      setSyncingServerId(serverId);
      setErrorMsg(null);
      const res = await syncMCPServer(apiBase, serverId);
      setServers((prev) => prev.map((s) => (s.id === res.server.id ? res.server : s)));
      setSuccessMsg(res.message);
      if (onToolsUpdated) onToolsUpdated();
    } catch (err: any) {
      setErrorMsg(err.message || 'Lỗi khi làm mới tools từ MCP server.');
    } finally {
      setSyncingServerId(null);
    }
  };

  // Delete server
  const handleDeleteServer = async (server: UserMCPServerItem) => {
    if (!window.confirm(`Bạn có chắc chắn muốn xóa máy chủ MCP "${server.name}"?`)) {
      return;
    }
    try {
      await deleteMCPServer(apiBase, server.id);
      setServers((prev) => prev.filter((s) => s.id !== server.id));
      setSuccessMsg(`Đã xóa máy chủ "${server.name}".`);
      if (onToolsUpdated) onToolsUpdated();
    } catch (err: any) {
      setErrorMsg(err.message || 'Lỗi khi xóa máy chủ MCP.');
    }
  };

  // Test connection in modal
  const handleTestConnection = async () => {
    try {
      setIsTesting(true);
      setTestResult(null);

      const headersObj: Record<string, string> = {};
      formData.headers.forEach(({ key, value }) => {
        if (key.trim()) headersObj[key.trim()] = value.trim();
      });

      const args = formData.argsStr
        .split(' ')
        .map((a) => a.trim())
        .filter(Boolean);

      const result = await testMCPServerConnection(apiBase, {
        transport_type: formData.transport_type,
        url: formData.url.trim() || undefined,
        command: formData.command.trim() || undefined,
        args: args.length > 0 ? args : undefined,
        headers: headersObj,
      });

      setTestResult(result);
    } catch (err: any) {
      setTestResult({
        success: false,
        message: err.message || 'Kết nối thất bại.',
        tools_count: 0,
        tools: [],
      });
    } finally {
      setIsTesting(false);
    }
  };

  // Save server (Add or Edit)
  const handleSaveServer = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!formData.name.trim()) {
      setErrorMsg('Vui lòng nhập tên máy chủ MCP.');
      return;
    }

    try {
      setIsSaving(true);
      setErrorMsg(null);

      const headersObj: Record<string, string> = {};
      formData.headers.forEach(({ key, value }) => {
        if (key.trim()) headersObj[key.trim()] = value.trim();
      });

      const args = formData.argsStr
        .split(' ')
        .map((a) => a.trim())
        .filter(Boolean);

      if (editingServer) {
        const updated = await updateMCPServer(apiBase, editingServer.id, {
          name: formData.name.trim(),
          description: formData.description.trim() || undefined,
          transport_type: formData.transport_type,
          url: formData.url.trim() || undefined,
          command: formData.command.trim() || undefined,
          args: args,
          headers: headersObj,
        });
        setServers((prev) => prev.map((s) => (s.id === updated.id ? updated : s)));
        setSuccessMsg(`Đã cập nhật máy chủ "${updated.name}".`);
      } else {
        const created = await createMCPServer(apiBase, {
          name: formData.name.trim(),
          description: formData.description.trim() || undefined,
          transport_type: formData.transport_type,
          url: formData.url.trim() || undefined,
          command: formData.command.trim() || undefined,
          args: args,
          headers: headersObj,
          is_active: true,
          auto_sync: true,
        });
        setServers((prev) => [created, ...prev]);
        setSuccessMsg(`Đã thêm máy chủ MCP "${created.name}".`);
      }

      setIsModalOpen(false);
      if (onToolsUpdated) onToolsUpdated();
    } catch (err: any) {
      setErrorMsg(err.message || 'Lỗi khi lưu máy chủ MCP.');
    } finally {
      setIsSaving(false);
    }
  };

  const copyToClipboard = (text: string, id: string) => {
    navigator.clipboard.writeText(text);
    setCopiedId(id);
    setTimeout(() => setCopiedId(null), 2000);
  };

  const toggleExpand = (id: string) => {
    setExpandedServerIds((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const totalTools = servers.reduce((acc, s) => acc + (s.tools_count || 0), 0);
  const activeServers = servers.filter((s) => s.is_active).length;

  return (
    <div className="space-y-6">
      {/* Header & Quick Action */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-[#E5E0D6] dark:border-zinc-800">
        <div>
          <div className="flex items-center gap-2">
            <Server className="size-5 text-[#c96442]" />
            <h3 className="text-base font-semibold text-[#141413] dark:text-zinc-100">
              Máy chủ MCP (Model Context Protocol)
            </h3>
          </div>
          <p className="text-xs text-[#5b5950] dark:text-zinc-400 mt-1 max-w-xl">
            Tích hợp các máy chủ MCP bên ngoài (SSE, HTTP, Microservices) để mở rộng bộ công cụ
            cho AI Agent trong các cuộc trò chuyện.
          </p>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={loadServers}
            disabled={loading}
            title="Tải lại danh sách"
            className="p-2 rounded-xl border border-[#E5E0D6] dark:border-zinc-800 text-[#5b5950] dark:text-zinc-400 hover:text-[#141413] dark:hover:text-white hover:bg-white dark:hover:bg-zinc-800 transition cursor-pointer"
          >
            <RefreshCw className={`size-4 ${loading ? 'animate-spin' : ''}`} />
          </button>
          <button
            type="button"
            onClick={handleOpenAddModal}
            className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-[#c96442] text-white text-xs font-medium hover:bg-[#b55535] transition shadow-2xs cursor-pointer"
          >
            <Plus className="size-3.5" />
            <span>Thêm Máy chủ MCP</span>
          </button>
        </div>
      </div>

      {/* Stats Overview */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        <div className="p-3.5 rounded-xl bg-white dark:bg-zinc-800/80 border border-[#E5E0D6] dark:border-zinc-800 shadow-2xs">
          <span className="text-[11px] font-medium text-[#7d7a6e] dark:text-zinc-400">
            Tổng số máy chủ
          </span>
          <p className="text-xl font-bold text-[#141413] dark:text-white mt-1">
            {servers.length}
          </p>
        </div>
        <div className="p-3.5 rounded-xl bg-white dark:bg-zinc-800/80 border border-[#E5E0D6] dark:border-zinc-800 shadow-2xs">
          <span className="text-[11px] font-medium text-[#7d7a6e] dark:text-zinc-400">
            Đang hoạt động (Active)
          </span>
          <p className="text-xl font-bold text-[#2c6e49] dark:text-emerald-400 mt-1">
            {activeServers}
          </p>
        </div>
        <div className="p-3.5 rounded-xl bg-white dark:bg-zinc-800/80 border border-[#E5E0D6] dark:border-zinc-800 shadow-2xs">
          <span className="text-[11px] font-medium text-[#7d7a6e] dark:text-zinc-400">
            Công cụ MCP nạp được
          </span>
          <p className="text-xl font-bold text-[#c96442] mt-1">{totalTools}</p>
        </div>
      </div>

      {/* Notifications */}
      {errorMsg && (
        <div className="flex items-start justify-between gap-2 p-3.5 rounded-xl bg-[#b53333]/10 border border-[#b53333]/30 text-[#b53333] dark:text-red-400 text-xs">
          <div className="flex items-center gap-2">
            <AlertCircle className="size-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
          <button
            type="button"
            onClick={() => setErrorMsg(null)}
            className="text-xs opacity-60 hover:opacity-100 cursor-pointer"
          >
            <X className="size-3.5" />
          </button>
        </div>
      )}

      {successMsg && (
        <div className="flex items-start justify-between gap-2 p-3.5 rounded-xl bg-[#2c6e49]/10 border border-[#2c6e49]/30 text-[#2c6e49] dark:text-emerald-400 text-xs">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="size-4 shrink-0" />
            <span>{successMsg}</span>
          </div>
          <button
            type="button"
            onClick={() => setSuccessMsg(null)}
            className="text-xs opacity-60 hover:opacity-100 cursor-pointer"
          >
            <X className="size-3.5" />
          </button>
        </div>
      )}

      {/* Server List */}
      {loading ? (
        <div className="py-12 flex flex-col items-center justify-center gap-3 text-[#7d7a6e] dark:text-zinc-400">
          <Loader2 className="size-6 animate-spin text-[#c96442]" />
          <span className="text-xs">Đang tải danh sách máy chủ MCP...</span>
        </div>
      ) : servers.length === 0 ? (
        <div className="py-10 px-6 rounded-2xl border border-dashed border-[#E5E0D6] dark:border-zinc-800 text-center bg-white/50 dark:bg-zinc-800/40">
          <div className="w-12 h-12 rounded-2xl bg-[#c96442]/10 text-[#c96442] flex items-center justify-center mx-auto mb-3">
            <Plug className="size-6" />
          </div>
          <h4 className="text-sm font-semibold text-[#141413] dark:text-zinc-200">
            Chưa có máy chủ MCP nào được kết nối
          </h4>
          <p className="text-xs text-[#5b5950] dark:text-zinc-400 max-w-md mx-auto mt-1 mb-4">
            Kết nối máy chủ MCP để cung cấp thêm các công cụ như GitHub, PostgreSQL, Docker,
            hoặc microservice tùy chỉnh cho Agent.
          </p>
          <button
            type="button"
            onClick={handleOpenAddModal}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-[#c96442] text-white text-xs font-medium hover:bg-[#b55535] transition shadow-2xs cursor-pointer"
          >
            <Plus className="size-3.5" />
            <span>Thêm Máy chủ MCP đầu tiên</span>
          </button>
        </div>
      ) : (
        <div className="space-y-4">
          {servers.map((server) => {
            const isExpanded = !!expandedServerIds[server.id];
            const isSyncing = syncingServerId === server.id;
            const enabledToolsCount = (server.tools_cache || []).filter(
              (t) => t.is_enabled,
            ).length;

            return (
              <div
                key={server.id}
                className={`rounded-2xl border transition-all ${
                  server.is_active
                    ? 'bg-white dark:bg-zinc-800/90 border-[#E5E0D6] dark:border-zinc-800 shadow-2xs'
                    : 'bg-[#FAF9F5]/70 dark:bg-zinc-900/60 border-[#EAE4D3] dark:border-zinc-800/60 opacity-80'
                }`}
              >
                {/* Server Main Row */}
                <div className="p-4 flex flex-col md:flex-row md:items-center justify-between gap-3">
                  <div className="flex items-start gap-3 flex-1 min-w-0">
                    {/* Status Dot */}
                    <div className="mt-1 shrink-0">
                      {server.status === 'connected' ? (
                        <span
                          className="flex h-2.5 w-2.5 rounded-full bg-emerald-500 shadow-sm"
                          title="Đã kết nối"
                        />
                      ) : server.status === 'error' ? (
                        <span
                          className="flex h-2.5 w-2.5 rounded-full bg-red-500 shadow-sm"
                          title={`Lỗi: ${server.last_error || 'Mất kết nối'}`}
                        />
                      ) : (
                        <span
                          className="flex h-2.5 w-2.5 rounded-full bg-zinc-400"
                          title="Chưa kết nối"
                        />
                      )}
                    </div>

                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <h4 className="text-sm font-semibold text-[#141413] dark:text-zinc-100 truncate">
                          {server.name}
                        </h4>
                        <span className="text-[10px] font-mono px-2 py-0.5 rounded-md bg-[#c96442]/10 text-[#c96442] font-semibold uppercase">
                          {server.transport_type}
                        </span>
                        {server.status === 'connected' ? (
                          <span className="text-[10px] px-2 py-0.5 rounded-md bg-emerald-500/10 text-emerald-600 dark:text-emerald-400 font-medium">
                            Connected
                          </span>
                        ) : server.status === 'error' ? (
                          <span className="text-[10px] px-2 py-0.5 rounded-md bg-red-500/10 text-red-600 dark:text-red-400 font-medium truncate max-w-[200px]" title={server.last_error || ''}>
                            Lỗi kết nối
                          </span>
                        ) : null}
                      </div>

                      {server.description && (
                        <p className="text-xs text-[#5b5950] dark:text-zinc-400 mt-1 line-clamp-1">
                          {server.description}
                        </p>
                      )}

                      {/* Endpoint / Command pill */}
                      <div className="flex items-center gap-1.5 mt-2">
                        <span className="text-[11px] font-mono text-[#7d7a6e] dark:text-zinc-400 bg-[#EAE4D3]/40 dark:bg-zinc-900/60 px-2 py-0.5 rounded border border-[#E5E0D6] dark:border-zinc-800 max-w-xs sm:max-w-md truncate">
                          {server.transport_type === 'stdio'
                            ? `${server.command} ${(server.args || []).join(' ')}`
                            : server.url}
                        </span>
                        {(server.url || server.command) && (
                          <button
                            type="button"
                            onClick={() =>
                              copyToClipboard(
                                server.url || server.command || '',
                                server.id,
                              )
                            }
                            className="p-1 rounded text-[#7d7a6e] hover:text-[#141413] dark:hover:text-white transition cursor-pointer"
                            title="Sao chép endpoint"
                          >
                            {copiedId === server.id ? (
                              <Check className="size-3 text-emerald-500" />
                            ) : (
                              <Copy className="size-3" />
                            )}
                          </button>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Actions & Toggle */}
                  <div className="flex items-center gap-2 self-end md:self-center shrink-0">
                    {/* Sync button */}
                    <button
                      type="button"
                      onClick={() => handleSyncServer(server.id)}
                      disabled={isSyncing}
                      title="Làm mới danh sách tools từ server"
                      className="p-2 rounded-xl border border-[#E5E0D6] dark:border-zinc-800 text-[#5b5950] dark:text-zinc-400 hover:text-[#141413] dark:hover:text-white hover:bg-[#FAF9F5] dark:hover:bg-zinc-800 transition cursor-pointer"
                    >
                      <RefreshCw
                        className={`size-3.5 ${isSyncing ? 'animate-spin text-[#c96442]' : ''}`}
                      />
                    </button>

                    {/* Edit button */}
                    <button
                      type="button"
                      onClick={() => handleOpenEditModal(server)}
                      title="Chỉnh sửa cấu hình"
                      className="p-2 rounded-xl border border-[#E5E0D6] dark:border-zinc-800 text-[#5b5950] dark:text-zinc-400 hover:text-[#141413] dark:hover:text-white hover:bg-[#FAF9F5] dark:hover:bg-zinc-800 transition cursor-pointer"
                    >
                      <Edit2 className="size-3.5" />
                    </button>

                    {/* Delete button */}
                    <button
                      type="button"
                      onClick={() => handleDeleteServer(server)}
                      title="Xóa máy chủ"
                      className="p-2 rounded-xl border border-[#E5E0D6] dark:border-zinc-800 text-[#5b5950] dark:text-zinc-400 hover:text-red-600 hover:bg-red-50 dark:hover:bg-red-950/20 transition cursor-pointer"
                    >
                      <Trash2 className="size-3.5" />
                    </button>

                    {/* Active Switch */}
                    <label className="flex items-center gap-1.5 ml-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={server.is_active}
                        onChange={() => handleToggleServer(server)}
                        className="sr-only"
                      />
                      <div
                        className={`w-9 h-5 rounded-full p-0.5 transition-colors ${
                          server.is_active ? 'bg-[#c96442]' : 'bg-zinc-300 dark:bg-zinc-700'
                        }`}
                      >
                        <div
                          className={`w-4 h-4 rounded-full bg-white transition-transform ${
                            server.is_active ? 'translate-x-4' : 'translate-x-0'
                          }`}
                        />
                      </div>
                      <span className="text-xs font-medium text-[#5b5950] dark:text-zinc-400">
                        {server.is_active ? 'Active' : 'Off'}
                      </span>
                    </label>
                  </div>
                </div>

                {/* Collapsible Tools Bar */}
                <div className="px-4 py-2 bg-[#EAE4D3]/30 dark:bg-zinc-900/40 border-t border-[#E5E0D6] dark:border-zinc-800 flex items-center justify-between text-xs">
                  <button
                    type="button"
                    onClick={() => toggleExpand(server.id)}
                    className="flex items-center gap-1.5 font-medium text-[#5b5950] dark:text-zinc-400 hover:text-[#141413] dark:hover:text-white transition cursor-pointer"
                  >
                    <Wrench className="size-3 text-[#c96442]" />
                    <span>
                      Công cụ nạp được: {enabledToolsCount}/{server.tools_count || 0} tools đang bật
                    </span>
                    {isExpanded ? (
                      <ChevronUp className="size-3.5 ml-1" />
                    ) : (
                      <ChevronDown className="size-3.5 ml-1" />
                    )}
                  </button>

                  <span className="text-[11px] text-[#7d7a6e] dark:text-zinc-500">
                    {server.updated_at
                      ? `Cập nhật: ${new Date(server.updated_at).toLocaleTimeString()}`
                      : ''}
                  </span>
                </div>

                {/* Collapsible Tools Accordion Content */}
                {isExpanded && (
                  <div className="p-4 bg-[#FAF9F5]/40 dark:bg-zinc-900/60 border-t border-[#E5E0D6] dark:border-zinc-800 space-y-2.5">
                    {(!server.tools_cache || server.tools_cache.length === 0) ? (
                      <p className="text-xs text-[#7d7a6e] dark:text-zinc-400 italic py-2 text-center">
                        Chưa có tools nào được nạp. Hãy bấm nút "Làm mới Tools" để kết nối và nạp danh sách công cụ.
                      </p>
                    ) : (
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
                        {server.tools_cache.map((tool: MCPToolItem) => (
                          <div
                            key={tool.name}
                            className={`p-3 rounded-xl border transition-colors flex items-start justify-between gap-3 ${
                              tool.is_enabled
                                ? 'bg-white dark:bg-zinc-800 border-[#E5E0D6] dark:border-zinc-800'
                                : 'bg-[#FAF9F5] dark:bg-zinc-900/80 border-[#EAE4D3] dark:border-zinc-850 opacity-60'
                            }`}
                          >
                            <div className="min-w-0 flex-1">
                              <div className="flex items-center gap-2">
                                <span className="text-xs font-mono font-semibold text-[#141413] dark:text-zinc-200">
                                  {tool.name}
                                </span>
                              </div>
                              {tool.description && (
                                <p className="text-[11px] text-[#5b5950] dark:text-zinc-400 mt-1 line-clamp-2">
                                  {tool.description}
                                </p>
                              )}
                              {tool.input_schema && (
                                <div className="mt-2 text-[10px] text-[#7d7a6e] dark:text-zinc-500">
                                  Tham số:{' '}
                                  {Object.keys(
                                    (tool.input_schema as any)?.properties || {},
                                  ).join(', ') || 'Không tham số'}
                                </div>
                              )}
                            </div>

                            <label className="shrink-0 flex items-center cursor-pointer mt-0.5">
                              <input
                                type="checkbox"
                                checked={tool.is_enabled}
                                onChange={() =>
                                  handleToggleTool(server, tool.name, tool.is_enabled)
                                }
                                className="sr-only"
                              />
                              <div
                                className={`w-7 h-4 rounded-full p-0.5 transition-colors ${
                                  tool.is_enabled ? 'bg-[#c96442]' : 'bg-zinc-300 dark:bg-zinc-700'
                                }`}
                              >
                                <div
                                  className={`w-3 h-3 rounded-full bg-white transition-transform ${
                                    tool.is_enabled ? 'translate-x-3' : 'translate-x-0'
                                  }`}
                                />
                              </div>
                            </label>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {/* Modal: Add or Edit MCP Server */}
      {isModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/40 backdrop-blur-xs">
          <div className="w-full max-w-xl bg-white dark:bg-zinc-900 border border-[#E5E0D6] dark:border-zinc-800 rounded-3xl shadow-2xl overflow-hidden flex flex-col max-h-[90vh]">
            {/* Modal Header */}
            <div className="px-6 py-4 border-b border-[#E5E0D6] dark:border-zinc-800 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <Server className="size-5 text-[#c96442]" />
                <h3 className="text-base font-semibold text-[#141413] dark:text-zinc-100">
                  {editingServer ? 'Chỉnh sửa Máy chủ MCP' : 'Thêm Máy chủ MCP'}
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setIsModalOpen(false)}
                className="p-1 rounded-lg text-[#7d7a6e] hover:text-[#141413] dark:hover:text-white transition cursor-pointer"
              >
                <X className="size-5" />
              </button>
            </div>

            {/* Modal Body */}
            <form onSubmit={handleSaveServer} className="p-6 overflow-y-auto space-y-4 flex-1">
              <div>
                <label className="block text-xs font-medium text-[#141413] dark:text-zinc-300 mb-1">
                  Tên máy chủ <span className="text-[#c96442]">*</span>
                </label>
                <input
                  type="text"
                  required
                  value={formData.name}
                  onChange={(e) => setFormData({ ...formData, name: e.target.value })}
                  placeholder="vd: GitHub Tools, Dedicated Microservice, Database MCP"
                  className="w-full px-3.5 py-2 text-xs rounded-xl bg-[#FAF9F5] dark:bg-zinc-800 border border-[#E5E0D6] dark:border-zinc-700 text-[#141413] dark:text-white placeholder-[#7d7a6e]/50 focus:outline-hidden focus:border-[#c96442]"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-[#141413] dark:text-zinc-300 mb-1">
                  Mô tả (tùy chọn)
                </label>
                <input
                  type="text"
                  value={formData.description}
                  onChange={(e) => setFormData({ ...formData, description: e.target.value })}
                  placeholder="Mô tả chức năng của máy chủ này"
                  className="w-full px-3.5 py-2 text-xs rounded-xl bg-[#FAF9F5] dark:bg-zinc-800 border border-[#E5E0D6] dark:border-zinc-700 text-[#141413] dark:text-white placeholder-[#7d7a6e]/50 focus:outline-hidden focus:border-[#c96442]"
                />
              </div>

              <div>
                <label className="block text-xs font-medium text-[#141413] dark:text-zinc-300 mb-1">
                  Loại kết nối (Transport) <span className="text-[#c96442]">*</span>
                </label>
                <div className="grid grid-cols-3 gap-2">
                  {[
                    { id: 'sse', label: 'SSE (Server-Sent Events)' },
                    { id: 'http', label: 'HTTP / JSON-RPC' },
                    { id: 'stdio', label: 'stdio (Local Process)' },
                  ].map((t) => (
                    <button
                      key={t.id}
                      type="button"
                      onClick={() => setFormData({ ...formData, transport_type: t.id })}
                      className={`py-2 px-3 text-xs rounded-xl border text-center transition font-medium cursor-pointer ${
                        formData.transport_type === t.id
                          ? 'bg-[#c96442]/10 border-[#c96442] text-[#c96442]'
                          : 'bg-[#FAF9F5] dark:bg-zinc-800 border-[#E5E0D6] dark:border-zinc-700 text-[#5b5950] dark:text-zinc-400 hover:text-[#141413] dark:hover:text-white'
                      }`}
                    >
                      {t.label}
                    </button>
                  ))}
                </div>
              </div>

              {formData.transport_type !== 'stdio' ? (
                <div>
                  <label className="block text-xs font-medium text-[#141413] dark:text-zinc-300 mb-1">
                    Endpoint URL <span className="text-[#c96442]">*</span>
                  </label>
                  <input
                    type="url"
                    required
                    value={formData.url}
                    onChange={(e) => setFormData({ ...formData, url: e.target.value })}
                    placeholder={
                      formData.transport_type === 'sse'
                        ? 'https://example.com/sse hoặc http://localhost:8000/sse'
                        : 'http://mcp-server:8003/mcp/tools/list'
                    }
                    className="w-full px-3.5 py-2 text-xs rounded-xl bg-[#FAF9F5] dark:bg-zinc-800 border border-[#E5E0D6] dark:border-zinc-700 text-[#141413] dark:text-white placeholder-[#7d7a6e]/50 font-mono focus:outline-hidden focus:border-[#c96442]"
                  />
                  <p className="text-[11px] text-[#7d7a6e] dark:text-zinc-400 mt-1">
                    Hỗ trợ máy chủ MCP chạy qua HTTP JSON-RPC 2.0 hoặc SSE Stream.
                  </p>
                </div>
              ) : (
                <div className="space-y-3 p-3 rounded-xl bg-amber-500/10 border border-amber-500/20">
                  <div>
                    <label className="block text-xs font-medium text-[#141413] dark:text-zinc-300 mb-1">
                      Lệnh thực thi (Command) <span className="text-[#c96442]">*</span>
                    </label>
                    <input
                      type="text"
                      required
                      value={formData.command}
                      onChange={(e) => setFormData({ ...formData, command: e.target.value })}
                      placeholder="vd: npx, python, docker"
                      className="w-full px-3.5 py-2 text-xs rounded-xl bg-white dark:bg-zinc-800 border border-[#E5E0D6] dark:border-zinc-700 text-[#141413] dark:text-white font-mono focus:outline-hidden focus:border-[#c96442]"
                    />
                  </div>
                  <div>
                    <label className="block text-xs font-medium text-[#141413] dark:text-zinc-300 mb-1">
                      Đối số dòng lệnh (Arguments)
                    </label>
                    <input
                      type="text"
                      value={formData.argsStr}
                      onChange={(e) => setFormData({ ...formData, argsStr: e.target.value })}
                      placeholder="-y @modelcontextprotocol/server-postgres ..."
                      className="w-full px-3.5 py-2 text-xs rounded-xl bg-white dark:bg-zinc-800 border border-[#E5E0D6] dark:border-zinc-700 text-[#141413] dark:text-white font-mono focus:outline-hidden focus:border-[#c96442]"
                    />
                  </div>
                  <p className="text-[11px] text-amber-700 dark:text-amber-400">
                    Lưu ý: Chế độ stdio chỉ dành cho tài khoản Admin vì lý do an toàn hệ thống.
                  </p>
                </div>
              )}

              {/* Custom Headers */}
              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="text-xs font-medium text-[#141413] dark:text-zinc-300">
                    Custom Headers (API Key, Bearer Token)
                  </label>
                  <button
                    type="button"
                    onClick={() =>
                      setFormData({
                        ...formData,
                        headers: [...formData.headers, { key: '', value: '' }],
                      })
                    }
                    className="text-[11px] text-[#c96442] hover:underline font-medium cursor-pointer"
                  >
                    + Thêm Header
                  </button>
                </div>

                <div className="space-y-2">
                  {formData.headers.map((h, idx) => (
                    <div key={idx} className="flex items-center gap-2">
                      <input
                        type="text"
                        placeholder="Header Key (vd: Authorization)"
                        value={h.key}
                        onChange={(e) => {
                          const nextHeaders = [...formData.headers];
                          nextHeaders[idx].key = e.target.value;
                          setFormData({ ...formData, headers: nextHeaders });
                        }}
                        className="w-1/2 px-3 py-1.5 text-xs rounded-lg bg-[#FAF9F5] dark:bg-zinc-800 border border-[#E5E0D6] dark:border-zinc-700 text-[#141413] dark:text-white placeholder-[#7d7a6e]/50 font-mono focus:outline-hidden focus:border-[#c96442]"
                      />
                      <input
                        type="password"
                        placeholder="Header Value (vd: Bearer ghp_...)"
                        value={h.value}
                        onChange={(e) => {
                          const nextHeaders = [...formData.headers];
                          nextHeaders[idx].value = e.target.value;
                          setFormData({ ...formData, headers: nextHeaders });
                        }}
                        className="w-1/2 px-3 py-1.5 text-xs rounded-lg bg-[#FAF9F5] dark:bg-zinc-800 border border-[#E5E0D6] dark:border-zinc-700 text-[#141413] dark:text-white placeholder-[#7d7a6e]/50 font-mono focus:outline-hidden focus:border-[#c96442]"
                      />
                      {formData.headers.length > 1 && (
                        <button
                          type="button"
                          onClick={() => {
                            const nextHeaders = formData.headers.filter((_, i) => i !== idx);
                            setFormData({ ...formData, headers: nextHeaders });
                          }}
                          className="p-1.5 text-[#7d7a6e] hover:text-red-500 cursor-pointer"
                        >
                          <X className="size-3.5" />
                        </button>
                      )}
                    </div>
                  ))}
                </div>
              </div>

              {/* Test Connection Section */}
              <div className="pt-2">
                <button
                  type="button"
                  onClick={handleTestConnection}
                  disabled={isTesting || (!formData.url && !formData.command)}
                  className="w-full py-2 px-4 rounded-xl border border-[#c96442]/30 text-[#c96442] hover:bg-[#c96442]/5 text-xs font-medium transition flex items-center justify-center gap-2 cursor-pointer disabled:opacity-50"
                >
                  {isTesting ? (
                    <>
                      <Loader2 className="size-3.5 animate-spin" />
                      <span>Đang kiểm tra kết nối...</span>
                    </>
                  ) : (
                    <>
                      <Plug className="size-3.5" />
                      <span>Kiểm tra kết nối &amp; Lấy thử Tools</span>
                    </>
                  )}
                </button>

                {testResult && (
                  <div
                    className={`mt-3 p-3 rounded-xl text-xs border ${
                      testResult.success
                        ? 'bg-[#2c6e49]/10 border-[#2c6e49]/30 text-[#2c6e49] dark:text-emerald-400'
                        : 'bg-[#b53333]/10 border-[#b53333]/30 text-[#b53333] dark:text-red-400'
                    }`}
                  >
                    <div className="flex items-center gap-2 font-medium">
                      {testResult.success ? (
                        <CheckCircle2 className="size-4 shrink-0" />
                      ) : (
                        <AlertCircle className="size-4 shrink-0" />
                      )}
                      <span>{testResult.message}</span>
                    </div>

                    {testResult.success && testResult.tools.length > 0 && (
                      <div className="mt-2 pt-2 border-t border-[#2c6e49]/20 text-[11px] space-y-1">
                        <span className="font-semibold text-[#141413] dark:text-zinc-200">
                          Các công cụ phát hiện:
                        </span>
                        <div className="flex flex-wrap gap-1 mt-1">
                          {testResult.tools.map((t) => (
                            <span
                              key={t.name}
                              className="px-2 py-0.5 rounded bg-white/80 dark:bg-zinc-800 text-[#141413] dark:text-zinc-200 font-mono text-[10px] border border-[#2c6e49]/20"
                            >
                              {t.name}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Modal Actions */}
              <div className="pt-4 border-t border-[#E5E0D6] dark:border-zinc-800 flex items-center justify-end gap-3">
                <button
                  type="button"
                  onClick={() => setIsModalOpen(false)}
                  className="px-4 py-2 rounded-xl border border-[#E5E0D6] dark:border-zinc-700 text-xs font-medium text-[#5b5950] dark:text-zinc-400 hover:text-[#141413] dark:hover:text-white transition cursor-pointer"
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  disabled={isSaving}
                  className="px-5 py-2 rounded-xl bg-[#c96442] text-white text-xs font-medium hover:bg-[#b55535] transition shadow-2xs flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                >
                  {isSaving && <Loader2 className="size-3.5 animate-spin" />}
                  <span>{editingServer ? 'Cập nhật' : 'Lưu & Kết nối'}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};
