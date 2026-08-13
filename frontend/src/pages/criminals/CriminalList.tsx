import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router-dom';
import {
  Users,
  Plus,
  Search,
  Filter,
  LayoutGrid,
  List,
  Shield,
  Download,
  Trash2,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  Eye,
  Edit3
} from 'lucide-react';

import { criminalService } from '../../services/criminalService';
import { Criminal, CriminalFilterParams } from '../../types';
import { DataTable, Column } from '../../components/common/DataTable';
import { CriminalCard } from '../../components/criminals/CriminalCard';
import { ConfirmationDialog } from '../../components/common/ConfirmationDialog';

export const CriminalList: React.FC = () => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();

  const [viewMode, setViewMode] = useState<'table' | 'grid'>('table');
  const [selectedIds, setSelectedIds] = useState<number[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [dangerFilter, setDangerFilter] = useState('all');
  const [statusFilter, setStatusFilter] = useState('all');
  const [page, setPage] = useState(1);
  const [pageSize] = useState(10);
  const [sortBy, setSortBy] = useState('created_at');
  const [sortOrder, setSortOrder] = useState<'asc' | 'desc'>('desc');

  const [deleteTargetId, setDeleteTargetId] = useState<number | null>(null);
  const [showBulkDeleteModal, setShowBulkDeleteModal] = useState(false);
  const [showBulkStatusModal, setShowBulkStatusModal] = useState(false);
  const [bulkNewStatus, setBulkNewStatus] = useState<string>('ARRESTED');

  // Fetch Criminal List Query
  const filterParams: CriminalFilterParams = {
    query: searchQuery || undefined,
    danger_level: dangerFilter !== 'all' ? dangerFilter : undefined,
    arrest_status: statusFilter !== 'all' ? statusFilter : undefined,
    sort_by: sortBy,
    sort_order: sortOrder,
    page,
    size: pageSize,
  };

  const { data, isLoading, refetch, isRefetching } = useQuery({
    queryKey: ['criminals', filterParams],
    queryFn: () => criminalService.getCriminals(filterParams),
  });

  // Fetch Statistics Query
  const { data: stats } = useQuery({
    queryKey: ['criminalStats'],
    queryFn: () => criminalService.getStatistics(),
  });

  // Single Delete Mutation
  const deleteMutation = useMutation({
    mutationFn: (id: number) => criminalService.deleteCriminal(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['criminals'] });
      queryClient.invalidateQueries({ queryKey: ['criminalStats'] });
      setDeleteTargetId(null);
    },
  });

  // Bulk Action Mutation
  const bulkMutation = useMutation({
    mutationFn: (vars: { ids: number[]; action: 'delete' | 'update_status'; statusValue?: string }) =>
      criminalService.performBulkAction(vars.ids, vars.action, vars.statusValue),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['criminals'] });
      queryClient.invalidateQueries({ queryKey: ['criminalStats'] });
      setSelectedIds([]);
      setShowBulkDeleteModal(false);
      setShowBulkStatusModal(false);
    },
  });

  const handleSelectRow = (id: number) => {
    setSelectedIds((prev) =>
      prev.includes(id) ? prev.filter((i) => i !== id) : [...prev, id]
    );
  };

  const handleSelectAll = () => {
    if (!data) return;
    if (selectedIds.length === data.items.length) {
      setSelectedIds([]);
    } else {
      setSelectedIds(data.items.map((c) => c.id));
    }
  };

  const exportCSV = () => {
    if (!data || data.items.length === 0) return;
    const headers = ['ID', 'Code', 'Full Name', 'Alias', 'Gender', 'Age', 'Danger Level', 'Status', 'City', 'Country'];
    const rows = data.items.map((c) => [
      c.id,
      c.criminal_code,
      `"${c.full_name}"`,
      `"${c.alias || ''}"`,
      c.gender,
      c.age || '',
      c.danger_level,
      c.arrest_status,
      `"${c.city || ''}"`,
      `"${c.country || ''}"`,
    ]);

    const csvContent = 'data:text/csv;charset=utf-8,' + [headers.join(','), ...rows.map((r) => r.join(','))].join('\n');
    const encodedUri = encodeURI(csvContent);
    const link = document.createElement('a');
    link.setAttribute('href', encodedUri);
    link.setAttribute('download', `criminal_database_export_${new Date().toISOString().split('T')[0]}.csv`);
    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);
  };

  const columns: Column<Criminal>[] = [
    {
      key: 'criminal_code',
      header: 'Criminal Code',
      accessor: (row) => (
        <span className="font-mono text-cyan-400 font-bold">{row.criminal_code}</span>
      ),
      sortable: true,
    },
    {
      key: 'full_name',
      header: 'Full Name & Alias',
      accessor: (row) => (
        <div>
          <div className="font-bold text-slate-100">{row.full_name}</div>
          {row.alias && <div className="text-[11px] text-indigo-400 italic">"{row.alias}"</div>}
        </div>
      ),
      sortable: true,
    },
    {
      key: 'category_name',
      header: 'Crime Category',
      accessor: (row) => <span className="text-slate-300 font-medium">{row.category_name}</span>,
    },
    {
      key: 'danger_level',
      header: 'Risk Level',
      accessor: (row) => {
        const getStyle = (lvl: string) => {
          switch (lvl) {
            case 'Extreme':
              return 'bg-rose-500/10 text-rose-400 border-rose-500/20';
            case 'High':
              return 'bg-amber-500/10 text-amber-400 border-amber-500/20';
            default:
              return 'bg-cyan-500/10 text-cyan-400 border-cyan-500/20';
          }
        };
        return (
          <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase border ${getStyle(row.danger_level)}`}>
            {row.danger_level}
          </span>
        );
      },
      sortable: true,
    },
    {
      key: 'arrest_status',
      header: 'Status',
      accessor: (row) => (
        <span
          className={`px-2 py-0.5 rounded-md text-[10px] font-bold uppercase tracking-wider ${
            row.arrest_status === 'WANTED'
              ? 'bg-rose-500 text-white'
              : 'bg-emerald-500/20 text-emerald-400 border border-emerald-500/30'
          }`}
        >
          {row.arrest_status}
        </span>
      ),
      sortable: true,
    },
    {
      key: 'city',
      header: 'Location',
      accessor: (row) => <span className="text-slate-400">{row.city ? `${row.city}, ${row.country}` : 'N/A'}</span>,
    },
    {
      key: 'actions',
      header: 'Actions',
      accessor: (row) => (
        <div className="flex items-center space-x-2">
          <Link
            to={`/criminals/${row.id}`}
            className="p-1.5 rounded-lg text-cyan-400 hover:bg-cyan-500/10 transition"
            title="View Details"
          >
            <Eye className="w-4 h-4" />
          </Link>
          <Link
            to={`/criminals/edit/${row.id}`}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition"
            title="Edit Record"
          >
            <Edit3 className="w-4 h-4" />
          </Link>
          <button
            onClick={() => setDeleteTargetId(row.id)}
            className="p-1.5 rounded-lg text-rose-400 hover:bg-rose-500/10 transition"
            title="Delete Record"
          >
            <Trash2 className="w-4 h-4" />
          </button>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6 pb-12">
      {/* Top Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 glass-panel p-6 rounded-3xl border border-slate-800">
        <div>
          <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider bg-cyan-500/10 text-cyan-400 border border-cyan-500/20">
            Criminal Master Registry
          </span>
          <h1 className="text-2xl md:text-3xl font-extrabold text-white tracking-tight mt-1">
            Criminal Database Management
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Manage offender records, physical traits, arrest statuses, and mugshot photo archives.
          </p>
        </div>

        <div className="flex items-center space-x-3">
          <Link
            to="/criminals/categories"
            className="px-4 py-2.5 rounded-xl bg-slate-900 border border-slate-800 text-xs font-semibold text-slate-300 hover:text-white transition"
          >
            Crime Categories
          </Link>

          <Link
            to="/criminals/new"
            className="flex items-center space-x-2 px-4 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-indigo-600 text-white font-bold text-xs shadow-lg shadow-cyan-500/20 hover:from-cyan-400 hover:to-indigo-500 transition"
          >
            <Plus className="w-4 h-4" />
            <span>Register Criminal</span>
          </Link>
        </div>
      </div>

      {/* Metrics Header Bar */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="glass-panel p-4 rounded-2xl border border-slate-800">
          <p className="text-[10px] uppercase tracking-wider font-bold text-slate-400">Total Criminals</p>
          <p className="text-2xl font-extrabold text-white mt-1">{stats?.total_criminals || 0}</p>
        </div>
        <div className="glass-panel p-4 rounded-2xl border border-slate-800">
          <p className="text-[10px] uppercase tracking-wider font-bold text-rose-400">Most Wanted (High Risk)</p>
          <p className="text-2xl font-extrabold text-rose-400 mt-1">{stats?.most_wanted || 0}</p>
        </div>
        <div className="glass-panel p-4 rounded-2xl border border-slate-800">
          <p className="text-[10px] uppercase tracking-wider font-bold text-emerald-400">Arrested / In Custody</p>
          <p className="text-2xl font-extrabold text-emerald-400 mt-1">{stats?.arrested || 0}</p>
        </div>
        <div className="glass-panel p-4 rounded-2xl border border-slate-800">
          <p className="text-[10px] uppercase tracking-wider font-bold text-cyan-400">Active Open Cases</p>
          <p className="text-2xl font-extrabold text-cyan-400 mt-1">{stats?.active_cases || 0}</p>
        </div>
      </div>

      {/* Controls & Filter Bar */}
      <div className="glass-panel p-4 rounded-2xl border border-slate-800 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div className="flex items-center space-x-3 flex-1 max-w-lg">
          <div className="relative w-full">
            <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 w-4 h-4 text-slate-400" />
            <input
              type="text"
              placeholder="Search by name, alias, criminal code, city..."
              value={searchQuery}
              onChange={(e) => {
                setSearchQuery(e.target.value);
                setPage(1);
              }}
              className="w-full bg-slate-900 border border-slate-800 rounded-xl pl-10 pr-4 py-2 text-xs text-slate-200 focus:outline-none focus:border-cyan-500"
            />
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {/* Danger Level Filter */}
          <div className="flex items-center space-x-1.5 bg-slate-900 border border-slate-800 rounded-xl px-3 py-1.5 text-xs">
            <span className="text-slate-400">Risk:</span>
            <select
              value={dangerFilter}
              onChange={(e) => {
                setDangerFilter(e.target.value);
                setPage(1);
              }}
              className="bg-transparent text-slate-200 font-semibold focus:outline-none pr-1"
            >
              <option value="all" className="bg-slate-900">All Risk Levels</option>
              <option value="Extreme" className="bg-slate-900">Extreme Risk</option>
              <option value="High" className="bg-slate-900">High Risk</option>
              <option value="Medium" className="bg-slate-900">Medium Risk</option>
              <option value="Low" className="bg-slate-900">Low Risk</option>
            </select>
          </div>

          {/* Status Filter */}
          <div className="flex items-center space-x-1.5 bg-slate-900 border border-slate-800 rounded-xl px-3 py-1.5 text-xs">
            <span className="text-slate-400">Status:</span>
            <select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="bg-transparent text-slate-200 font-semibold focus:outline-none pr-1"
            >
              <option value="all" className="bg-slate-900">All Statuses</option>
              <option value="WANTED" className="bg-slate-900">WANTED</option>
              <option value="ARRESTED" className="bg-slate-900">ARRESTED</option>
              <option value="IN_CUSTODY" className="bg-slate-900">IN CUSTODY</option>
              <option value="ON_BAIL" className="bg-slate-900">ON BAIL</option>
            </select>
          </div>

          {/* View Toggle (Table vs Grid) */}
          <div className="flex items-center space-x-1 bg-slate-900 border border-slate-800 rounded-xl p-1">
            <button
              onClick={() => setViewMode('table')}
              className={`p-1.5 rounded-lg transition ${
                viewMode === 'table' ? 'bg-cyan-500 text-slate-950 font-bold' : 'text-slate-400 hover:text-white'
              }`}
              title="Table View"
            >
              <List className="w-4 h-4" />
            </button>
            <button
              onClick={() => setViewMode('grid')}
              className={`p-1.5 rounded-lg transition ${
                viewMode === 'grid' ? 'bg-cyan-500 text-slate-950 font-bold' : 'text-slate-400 hover:text-white'
              }`}
              title="Grid Cards View"
            >
              <LayoutGrid className="w-4 h-4" />
            </button>
          </div>
        </div>
      </div>

      {/* Main Content Area */}
      {viewMode === 'table' ? (
        <DataTable
          data={data?.items || []}
          columns={columns}
          totalItems={data?.total || 0}
          currentPage={page}
          pageSize={pageSize}
          onPageChange={(p) => setPage(p)}
          onSort={(k) => {
            if (sortBy === k) {
              setSortOrder(sortOrder === 'asc' ? 'desc' : 'asc');
            } else {
              setSortBy(k);
              setSortOrder('desc');
            }
          }}
          selectedIds={selectedIds}
          onSelectRow={handleSelectRow}
          onSelectAll={handleSelectAll}
          onExportCSV={exportCSV}
          isLoading={isLoading}
          bulkActions={
            <div className="flex items-center space-x-2">
              <button
                onClick={() => setShowBulkStatusModal(true)}
                className="px-2.5 py-1 rounded-lg bg-indigo-500/20 text-indigo-400 border border-indigo-500/30 text-xs font-bold hover:bg-indigo-500/30 transition"
              >
                Update Status
              </button>
              <button
                onClick={() => setShowBulkDeleteModal(true)}
                className="px-2.5 py-1 rounded-lg bg-rose-500/20 text-rose-400 border border-rose-500/30 text-xs font-bold hover:bg-rose-500/30 transition"
              >
                Delete Selected
              </button>
            </div>
          }
        />
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
          {data?.items.map((criminal) => (
            <CriminalCard
              key={criminal.id}
              criminal={criminal}
              onDelete={(id) => setDeleteTargetId(id)}
            />
          ))}
        </div>
      )}

      {/* Confirmation Dialogs */}
      <ConfirmationDialog
        isOpen={deleteTargetId !== null}
        title="Delete Criminal Record"
        message="Are you sure you want to permanently delete this criminal record and all associated mugshots? This action cannot be undone."
        confirmLabel="Delete Record"
        variant="danger"
        isLoading={deleteMutation.isPending}
        onConfirm={() => deleteTargetId && deleteMutation.mutate(deleteTargetId)}
        onClose={() => setDeleteTargetId(null)}
      />

      <ConfirmationDialog
        isOpen={showBulkDeleteModal}
        title="Bulk Delete Criminal Records"
        message={`Are you sure you want to delete ${selectedIds.length} selected criminal records? All mugshot photo files will be removed from disk.`}
        confirmLabel="Bulk Delete"
        variant="danger"
        isLoading={bulkMutation.isPending}
        onConfirm={() => bulkMutation.mutate({ ids: selectedIds, action: 'delete' })}
        onClose={() => setShowBulkDeleteModal(false)}
      />
    </div>
  );
};
