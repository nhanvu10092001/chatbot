/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 *
 * Connected Accounts Tab (Composio Self-Hosted Multi-Tenant Personal Tools).
 */

import React, { useState, useEffect, useCallback } from 'react';
import {
  Mail,
  Calendar,
  Code,
  MessageSquare,
  ShieldCheck,
  CheckCircle2,
  AlertCircle,
  RefreshCw,
  Loader2,
  ExternalLink,
  Trash2,
  Lock,
  Sparkles,
} from 'lucide-react';
import { IntegrationAppItem } from '../../types';
import {
  fetchUserIntegrations,
  connectAccount,
  verifyAccount,
  disconnectAccount,
} from '../../api/connectedAccountsApi';

interface ConnectedAccountsTabProps {
  apiBase: string;
  onToolsUpdated?: () => void;
}

export const ConnectedAccountsTab: React.FC<ConnectedAccountsTabProps> = ({
  apiBase,
  onToolsUpdated,
}) => {
  const [apps, setApps] = useState<IntegrationAppItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [connectingApp, setConnectingApp] = useState<string | null>(null);
  const [disconnectingApp, setDisconnectingApp] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const loadIntegrations = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    setErrorMsg(null);
    try {
      const data = await fetchUserIntegrations(apiBase);
      setApps(data);
    } catch (err: any) {
      setErrorMsg(err.message || 'Không thể tải danh sách tài khoản liên kết');
    } finally {
      if (!silent) setLoading(false);
    }
  }, [apiBase]);

  useEffect(() => {
    loadIntegrations();
  }, [loadIntegrations]);

  const handleConnect = async (app: IntegrationAppItem) => {
    setErrorMsg(null);
    setSuccessMsg(null);
    setConnectingApp(app.app_name);

    // Open popup synchronously during user click so browser popup blocker never blocks it
    const width = 600;
    const height = 700;
    const left = window.screen.width / 2 - width / 2;
    const top = window.screen.height / 2 - height / 2;

    const authWindow = window.open(
      'about:blank',
      `oauth_${app.app_name}`,
      `width=${width},height=${height},top=${top},left=${left},status=yes,scrollbars=yes,resizable=yes`
    );

    try {
      // Calculate callback URL
      const currentOrigin = window.location.origin;
      const callbackUrl = `${currentOrigin}/api/accounts/callback?app=${app.app_name}`;

      const res = await connectAccount(apiBase, app.app_name, callbackUrl);

      if (res.auth_url) {
        let targetAuthUrl = res.auth_url;
        try {
          const parsed = new URL(targetAuthUrl, window.location.origin);
          if (!parsed.searchParams.has('apiURL')) {
            const defaultApiBase = `${window.location.protocol}//${window.location.hostname}:3003`;
            parsed.searchParams.set('apiURL', defaultApiBase);
            targetAuthUrl = parsed.toString();
          }
        } catch {
          // Keep raw auth_url if URL parsing fails
        }

        if (authWindow && !authWindow.closed) {
          authWindow.location.href = targetAuthUrl;
          authWindow.focus();
        } else {
          // If popup was blocked or closed, open direct in new tab
          window.open(targetAuthUrl, '_blank');
        }

        // Poll for popup closure to verify
        const timer = setInterval(async () => {
          if (!authWindow || authWindow.closed) {
            clearInterval(timer);
            setConnectingApp(null);
            // Verify connection
            try {
              await verifyAccount(apiBase, app.app_name, res.connection_id);
              setSuccessMsg(`Đã kiểm tra và cập nhật trạng thái kết nối với ${app.display_name}!`);
              await loadIntegrations(true);
              if (onToolsUpdated) onToolsUpdated();
            } catch {
              // Silent retry
              await loadIntegrations(true);
            }
          }
        }, 1500);
      } else {
        if (authWindow) authWindow.close();
        throw new Error('Không nhận được đường dẫn xác thực từ máy chủ');
      }
    } catch (err: any) {
      if (authWindow) authWindow.close();
      setErrorMsg(err.message || `Lỗi khi kết nối với ${app.display_name}`);
      setConnectingApp(null);
    }
  };

  const handleDisconnect = async (app: IntegrationAppItem) => {
    const confirm = window.confirm(
      `Bạn có chắc chắn muốn ngắt kết nối với ${app.display_name}? AI Agent sẽ không còn quyền truy cập dữ liệu từ tài khoản này.`
    );
    if (!confirm) return;

    setErrorMsg(null);
    setSuccessMsg(null);
    setDisconnectingApp(app.app_name);

    try {
      await disconnectAccount(apiBase, app.app_name);
      setSuccessMsg(`Đã ngắt kết nối tài khoản ${app.display_name}.`);
      await loadIntegrations(true);
      if (onToolsUpdated) onToolsUpdated();
    } catch (err: any) {
      setErrorMsg(err.message || `Lỗi khi ngắt kết nối ${app.display_name}`);
    } finally {
      setDisconnectingApp(null);
    }
  };

  const renderIcon = (iconName: string, category: string) => {
    switch (iconName.toLowerCase()) {
      case 'mail':
        return <Mail className="w-5 h-5 text-red-500 dark:text-red-400" />;
      case 'calendar':
        return <Calendar className="w-5 h-5 text-blue-500 dark:text-blue-400" />;
      case 'code':
        return <Code className="w-5 h-5 text-gray-800 dark:text-gray-200" />;
      case 'messagesquare':
        return <MessageSquare className="w-5 h-5 text-emerald-500 dark:text-emerald-400" />;
      default:
        return <Sparkles className="w-5 h-5 text-[#c96442]" />;
    }
  };

  return (
    <div className="space-y-6">
      {/* Header Info */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 pb-4 border-b border-[#E5E0D6] dark:border-zinc-800">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="font-semibold text-base text-[#141413] dark:text-white">
              Tài khoản dịch vụ cá nhân (Personal Services)
            </h3>
            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-800">
              <ShieldCheck className="w-3 h-3" />
              Zero-Leakage
            </span>
          </div>
          <p className="text-xs text-[#5b5950] dark:text-zinc-400 mt-1 max-w-2xl leading-relaxed">
            Kết nối an toàn các dịch vụ cá nhân (Gmail, Google Calendar, Outlook...) để AI Agent hỗ trợ đọc thư, tóm tắt và lên lịch. Toàn bộ phiên làm việc được cách ly riêng theo tài khoản của bạn và mã hóa nội bộ.
          </p>
        </div>

        <button
          onClick={() => loadIntegrations(false)}
          disabled={loading}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-[#5b5950] dark:text-zinc-300 bg-white dark:bg-zinc-800 border border-[#E5E0D6] dark:border-zinc-700 hover:bg-[#F9F8F6] dark:hover:bg-zinc-700 rounded-lg transition disabled:opacity-50 self-start sm:self-auto cursor-pointer"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} />
          <span>Làm mới</span>
        </button>
      </div>

      {/* Zero Leakage Privacy Guarantee Card */}
      <div className="flex items-start justify-between gap-3 p-3.5 rounded-xl bg-blue-50/70 dark:bg-blue-950/20 border border-blue-200/80 dark:border-blue-900/40 text-xs text-blue-900 dark:text-blue-200">
        <div className="flex items-start gap-3">
          <Lock className="w-4 h-4 text-blue-600 dark:text-blue-400 shrink-0 mt-0.5" />
          <div className="space-y-1">
            <p className="font-medium">Cam kết an toàn &amp; Bảo mật tuyệt đối</p>
            <p className="text-blue-700/90 dark:text-blue-300/80 leading-relaxed">
              Hệ thống chạy trên nền tảng <strong>Self-hosted Nango (100% Open-Source)</strong> cục bộ trong container Docker riêng. Toàn bộ mã xác thực OAuth được mã hóa chuẩn <strong>AES-256-GCM</strong> trong database nội bộ. Người dùng khác trong hệ thống tuyệt đối không thể xem, sử dụng hoặc đọc dữ liệu email/calendar của bạn.
            </p>
          </div>
        </div>
        <a
          href="http://localhost:3003"
          target="_blank"
          rel="noopener noreferrer"
          className="shrink-0 inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-medium text-blue-700 dark:text-blue-300 bg-white dark:bg-zinc-800 border border-blue-200 dark:border-blue-800 rounded-md hover:bg-blue-50 dark:hover:bg-zinc-700 transition"
          title="Mở Nango Admin Dashboard để cấu hình Client ID & Secret"
        >
          <span>Nango Dashboard</span>
          <ExternalLink className="w-3 h-3" />
        </a>
      </div>

      {/* Notifications */}
      {errorMsg && (
        <div className="flex items-center gap-2 p-3 rounded-lg bg-red-50 dark:bg-red-950/30 border border-red-200 dark:border-red-900/50 text-xs text-red-700 dark:text-red-300">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span className="flex-1">{errorMsg}</span>
        </div>
      )}

      {successMsg && (
        <div className="flex items-center gap-2 p-3 rounded-lg bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-900/50 text-xs text-emerald-700 dark:text-emerald-300">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span className="flex-1">{successMsg}</span>
        </div>
      )}

      {/* App Integrations List */}
      {loading ? (
        <div className="py-12 flex flex-col items-center justify-center gap-2 text-xs text-[#8a8780]">
          <Loader2 className="w-6 h-6 animate-spin text-[#c96442]" />
          <span>Đang tải thông tin dịch vụ cá nhân...</span>
        </div>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {apps.map((app) => {
            const isConn = app.is_connected;
            const isConnecting = connectingApp === app.app_name;
            const isDisconnecting = disconnectingApp === app.app_name;

            return (
              <div
                key={app.app_name}
                className={`relative flex flex-col justify-between p-4 rounded-xl border transition-all ${
                  isConn
                    ? 'bg-white dark:bg-zinc-800/80 border-emerald-200 dark:border-emerald-900/50 shadow-xs'
                    : 'bg-[#F9F8F6] dark:bg-zinc-800/40 border-[#E5E0D6] dark:border-zinc-800 hover:border-[#d4cebe]'
                }`}
              >
                <div>
                  <div className="flex items-start justify-between gap-3 mb-2.5">
                    <div className="flex items-center gap-3">
                      <div className="p-2 rounded-lg bg-white dark:bg-zinc-700 border border-[#E5E0D6] dark:border-zinc-600 shadow-xs">
                        {renderIcon(app.icon, app.category)}
                      </div>
                      <div>
                        <h4 className="font-medium text-sm text-[#141413] dark:text-white">
                          {app.display_name}
                        </h4>
                        <span className="text-[11px] text-[#8a8780] dark:text-zinc-400">
                          {app.category}
                        </span>
                      </div>
                    </div>

                    {isConn ? (
                      <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300">
                        <CheckCircle2 className="w-3 h-3" />
                        Đã kết nối
                      </span>
                    ) : (
                      <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[10px] font-medium bg-zinc-200/80 text-zinc-700 dark:bg-zinc-700 dark:text-zinc-300">
                        Chưa kết nối
                      </span>
                    )}
                  </div>

                  <p className="text-xs text-[#5b5950] dark:text-zinc-400 leading-relaxed mb-4">
                    {app.description}
                  </p>

                  {isConn && app.account_identifier && (
                    <div className="mb-4 p-2 rounded-lg bg-[#F5F3ED] dark:bg-zinc-750 border border-[#E5E0D6]/70 dark:border-zinc-700 text-[11px] text-[#141413] dark:text-zinc-200 flex items-center justify-between">
                      <span className="text-[#8a8780] dark:text-zinc-400">Tài khoản:</span>
                      <span className="font-mono font-medium truncate max-w-[200px]">
                        {app.account_identifier}
                      </span>
                    </div>
                  )}
                </div>

                {/* Card Actions */}
                <div className="pt-2 border-t border-[#E5E0D6]/60 dark:border-zinc-700/60 flex items-center justify-end gap-2">
                  {isConn ? (
                    <button
                      onClick={() => handleDisconnect(app)}
                      disabled={isDisconnecting}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-950/30 rounded-lg transition disabled:opacity-50 cursor-pointer"
                    >
                      {isDisconnecting ? (
                        <Loader2 className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <Trash2 className="w-3.5 h-3.5" />
                      )}
                      <span>Ngắt kết nối</span>
                    </button>
                  ) : (
                    <button
                      onClick={() => handleConnect(app)}
                      disabled={isConnecting}
                      className="inline-flex items-center gap-1.5 px-3.5 py-1.5 text-xs font-medium text-white bg-[#c96442] hover:bg-[#b1573a] rounded-lg shadow-xs transition disabled:opacity-50 cursor-pointer"
                    >
                      {isConnecting ? (
                        <>
                          <Loader2 className="w-3.5 h-3.5 animate-spin" />
                          <span>Đang mở xác thực...</span>
                        </>
                      ) : (
                        <>
                          <ExternalLink className="w-3.5 h-3.5" />
                          <span>Kết nối ngay</span>
                        </>
                      )}
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
