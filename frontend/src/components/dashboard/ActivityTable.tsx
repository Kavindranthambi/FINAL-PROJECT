import React, { useState } from 'react';
import { ShieldCheck, Search, Filter, Clock, User, Shield } from 'lucide-react';
import { RecentActivityItem } from '../../types';

interface ActivityTableProps {
  activities: RecentActivityItem[];
}

export const ActivityTable: React.FC<ActivityTableProps> = ({ activities }) => {
  const [filterText, setFilterText] = useState('');
  const [statusFilter, setStatusFilter] = useState<string>('all');

  const filtered = activities.filter((act) => {
    const matchesQuery =
      act.user.toLowerCase().includes(filterText.toLowerCase()) ||
      act.action.toLowerCase().includes(filterText.toLowerCase()) ||
      act.module.toLowerCase().includes(filterText.toLowerCase());

    const matchesStatus = statusFilter === 'all' || act.status === statusFilter;
    return matchesQuery && matchesStatus;
  });

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'danger':
        return 'bg-rose-500/10 text-rose-400 border-rose-500/20';
      case 'warning':
        return 'bg-amber-500/10 text-amber-400 border-amber-500/20';
      case 'success':
        return 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20';
      default:
        return 'bg-cyan-500/10 text-cyan-400 border-cyan-500/20';
    }
  };

  return (
    <div className="glass-panel rounded-2xl p-5 md:p-6 space-y-4">
      {/* Header controls */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div className="flex items-center space-x-2">
          <ShieldCheck className="w-5 h-5 text-cyan-400" />
          <h3 className="font-bold text-base text-slate-100">Live Security Audit Log</h3>
        </div>

        <div className="flex items-center space-x-3">
          <div className="relative">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-slate-400" />
            <input
              type="text"
              placeholder="Filter activities..."
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
              className="bg-slate-900 border border-slate-800 rounded-xl pl-9 pr-3 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-cyan-500/50"
            />
          </div>

          <div className="flex items-center space-x-1 bg-slate-900 border border-slate-800 rounded-xl p-1 text-xs">
            <Filter className="w-3.5 h-3.5 text-slate-400 ml-1.5" />
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="bg-transparent text-slate-300 text-xs focus:outline-none pr-2 py-0.5"
            >
              <option value="all" className="bg-slate-900">All Levels</option>
              <option value="danger" className="bg-slate-900">Matches & Alerts</option>
              <option value="success" className="bg-slate-900">Approvals & Auth</option>
              <option value="info" className="bg-slate-900">System Logs</option>
            </select>
          </div>
        </div>
      </div>

      {/* Data Table */}
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs border-collapse">
          <thead>
            <tr className="border-b border-slate-800 text-slate-400 uppercase tracking-wider font-semibold">
              <th className="py-3 px-4">Operator / User</th>
              <th className="py-3 px-4">Role</th>
              <th className="py-3 px-4">Action Triggered</th>
              <th className="py-3 px-4">Module Source</th>
              <th className="py-3 px-4">Timestamp</th>
              <th className="py-3 px-4 text-right">Status</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60">
            {filtered.length > 0 ? (
              filtered.map((act) => (
                <tr key={act.id} className="hover:bg-slate-900/60 transition group">
                  <td className="py-3 px-4 font-semibold text-slate-200 flex items-center space-x-2">
                    <div className="w-6 h-6 rounded-lg bg-slate-800 flex items-center justify-center text-slate-400 group-hover:text-cyan-400 transition">
                      <User className="w-3.5 h-3.5" />
                    </div>
                    <span>{act.user}</span>
                  </td>
                  <td className="py-3 px-4">
                    <span className="inline-flex items-center space-x-1 text-slate-400">
                      <Shield className="w-3 h-3 text-slate-500" />
                      <span>{act.role}</span>
                    </span>
                  </td>
                  <td className="py-3 px-4 font-mono font-medium text-cyan-300">{act.action}</td>
                  <td className="py-3 px-4 text-slate-300">{act.module}</td>
                  <td className="py-3 px-4 text-slate-400 flex items-center space-x-1.5">
                    <Clock className="w-3 h-3 text-slate-500" />
                    <span>{act.timestamp}</span>
                  </td>
                  <td className="py-3 px-4 text-right">
                    <span className={`inline-block px-2.5 py-1 rounded-full border text-[10px] font-bold uppercase tracking-wider ${getStatusBadge(act.status)}`}>
                      {act.status}
                    </span>
                  </td>
                </tr>
              ))
            ) : (
              <tr>
                <td colSpan={6} className="py-8 text-center text-slate-500">
                  No security activity logs match your filter criteria.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};
