/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React from 'react';
import { ApiKeyAdminItem, UpstreamModelItem } from '../../types';
import { AdminOverviewStats } from '../../api';

interface AdminOverviewTabProps {
  overview: AdminOverviewStats | null;
  apiKeys: ApiKeyAdminItem[];
  models: UpstreamModelItem[];
}

export const AdminOverviewTab: React.FC<AdminOverviewTabProps> = ({
  overview,
  apiKeys,
  models,
}) => {
  const stats = [
    {
      label: 'Active API Keys',
      value: `${overview?.active_keys ?? apiKeys.length} / ${overview?.total_keys ?? apiKeys.length}`,
    },
    {
      label: 'Upstream Models',
      value: `${overview?.enabled_models ?? models.length} / ${overview?.total_models ?? models.length}`,
    },
    {
      label: 'Total Chat Requests',
      value: overview?.total_requests ?? 0,
    },
    {
      label: 'Indexed UUIDv7 Files',
      value: overview?.indexed_files ?? 0,
    },
    {
      label: 'Saved User Memories',
      value: overview?.memories_count ?? 0,
    },
    {
      label: 'Daily Tasks',
      value: overview?.tasks_count ?? 0,
    },
    {
      label: 'Claude Projects',
      value: overview?.projects_count ?? 0,
    },
    {
      label: 'Custom Skills',
      value: overview?.custom_skills_count ?? 0,
    },
  ];

  return (
    <div className="grid grid-cols-2 sm:grid-cols-4 gap-4">
      {stats.map((stat) => (
        <div
          key={stat.label}
          className="p-4 rounded-2xl bg-white border border-[#E5E0D6] shadow-2xs space-y-1"
        >
          <div className="text-xs text-[#8a8780]">{stat.label}</div>
          <div className="font-serif text-2xl font-medium text-[#141413]">{stat.value}</div>
        </div>
      ))}
    </div>
  );
};

export default AdminOverviewTab;
