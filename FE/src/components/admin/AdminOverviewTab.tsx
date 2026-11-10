/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React from 'react';
import { AdminOverviewStats } from '../../types';

interface AdminOverviewTabProps {
  overview: AdminOverviewStats | null;
  tools?: any[];
  skills?: any[];
}

function formatBytes(bytes: number = 0): string {
  if (bytes === 0) return '0 B';
  const k = 1024;
  const sizes = ['B', 'KB', 'MB', 'GB', 'TB'];
  const i = Math.floor(Math.log(bytes) / Math.log(k));
  return parseFloat((bytes / Math.pow(k, i)).toFixed(1)) + ' ' + sizes[i];
}

export const AdminOverviewTab: React.FC<AdminOverviewTabProps> = ({
  overview,
  tools,
  skills,
}) => {
  const stats = [
    {
      label: 'Total Users',
      value: overview?.total_users ?? 0,
      description: `${overview?.active_users ?? 0} active, ${overview?.locked_users ?? 0} locked`,
    },
    {
      label: 'Active Users',
      value: overview?.active_users ?? 0,
    },
    {
      label: 'Locked Users',
      value: overview?.locked_users ?? 0,
    },
    {
      label: 'Storage Files',
      value: overview?.total_files ?? 0,
    },
    {
      label: 'Storage Size',
      value: formatBytes(overview?.storage_size_bytes ?? 0),
    },
    {
      label: 'System Tools',
      value: overview?.total_tools ?? tools?.length ?? 0,
    },
    {
      label: 'Skills',
      value: overview?.total_skills ?? skills?.length ?? 0,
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
          {stat.description && (
            <div className="text-[11px] text-[#8a8780]">{stat.description}</div>
          )}
        </div>
      ))}
    </div>
  );
};

export default AdminOverviewTab;
