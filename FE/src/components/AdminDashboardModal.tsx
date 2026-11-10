/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useState, useEffect } from 'react';
import {
  X,
  ShieldCheck,
  BarChart3,
  Check,
  Loader2,
  Users,
} from 'lucide-react';
import { UserAdminItem } from '../types';
import {
  AdminOverviewStats,
  fetchAllAdminConsoleData,
} from '../api';
import {
  AdminUsersTab,
  AdminOverviewTab,
} from './admin';

interface AdminDashboardModalProps {
  isOpen: boolean;
  onClose: () => void;
  apiBase: string;
  onModelsOrKeysUpdated?: () => void;
}

export default function AdminDashboardModal({
  isOpen,
  onClose,
  apiBase,
  onModelsOrKeysUpdated,
}: AdminDashboardModalProps) {
  const [activeTab, setActiveTab] = useState<'users' | 'overview'>('users');
  const [users, setUsers] = useState<UserAdminItem[]>([]);
  const [tools, setTools] = useState<any[]>([]);
  const [skills, setSkills] = useState<any[]>([]);
  const [overview, setOverview] = useState<AdminOverviewStats | null>(null);

  const [isLoading, setIsLoading] = useState(false);
  const [statusBanner, setStatusBanner] = useState<string | null>(null);

  const fetchAllAdminData = async () => {
    setIsLoading(true);
    try {
      const data = await fetchAllAdminConsoleData(apiBase);
      setUsers(data.users);
      setTools(data.tools || []);
      setSkills(data.skills || []);
      setOverview(data.overview);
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
                Quản lý Users, Phân quyền Tools & Skills, và Giám sát Hệ thống
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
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
          {isLoading && users.length === 0 ? (
            <div className="flex items-center justify-center h-48 text-sm text-[#8a8780] gap-2">
              <Loader2 className="size-5 animate-spin text-[#c96442]" />
              <span>Loading Admin Console...</span>
            </div>
          ) : activeTab === 'users' ? (
            <AdminUsersTab
              apiBase={apiBase}
              users={users}
              tools={tools}
              skills={skills}
              onRefresh={fetchAllAdminData}
              onModelsOrKeysUpdated={onModelsOrKeysUpdated || (() => {})}
              showNotice={showNotice}
            />
          ) : (
            <AdminOverviewTab
              overview={overview}
              tools={tools}
              skills={skills}
            />
          )}
        </div>
      </div>
    </div>
  );
}
