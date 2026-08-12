import React, { useState } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  ArrowUpDown,
  Download,
  CheckSquare,
  Square,
  Columns,
  Trash2,
  CheckCircle2,
  Filter,
  Search
} from 'lucide-react';

export interface Column<T> {
  key: string;
  header: string;
  accessor: (row: T) => React.ReactNode;
  sortable?: boolean;
  visibleDefault?: boolean;
}

interface DataTableProps<T> {
  data: T[];
  columns: Column<T>[];
  totalItems: number;
  currentPage: number;
  pageSize: number;
  onPageChange: (page: number) => void;
  onSort?: (key: string) => void;
  selectedIds?: number[];
  onSelectRow?: (id: number) => void;
  onSelectAll?: () => void;
  bulkActions?: React.ReactNode;
  onExportCSV?: () => void;
  isLoading?: boolean;
}

export function DataTable<T extends { id: number }>({
  data,
  columns,
  totalItems,
  currentPage,
  pageSize,
  onPageChange,
  onSort,
  selectedIds = [],
  onSelectRow,
  onSelectAll,
  bulkActions,
  onExportCSV,
  isLoading = false,
}: DataTableProps<T>) {
  // Column Visibility State
  const [visibleColumns, setVisibleColumns] = useState<Record<string, boolean>>(() => {
    const initial: Record<string, boolean> = {};
    columns.forEach((c) => {
      initial[c.key] = c.visibleDefault !== false;
    });
    return initial;
  });

  const [showColumnToggle, setShowColumnToggle] = useState(false);

  const toggleColumn = (key: string) => {
    setVisibleColumns((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const totalPages = Math.ceil(totalItems / pageSize) || 1;
  const isAllSelected = data.length > 0 && data.every((row) => selectedIds.includes(row.id));

  return (
    <div className="glass-panel rounded-3xl p-5 md:p-6 space-y-4 border border-slate-800">
      {/* Top Toolbar */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        {/* Bulk action slot or items indicator */}
        <div className="flex items-center space-x-3">
          {selectedIds.length > 0 ? (
            <div className="flex items-center space-x-3 bg-cyan-500/10 border border-cyan-500/20 px-3 py-1.5 rounded-xl">
              <span className="text-xs font-bold text-cyan-400">
                {selectedIds.length} Selected
              </span>
              {bulkActions}
            </div>
          ) : (
            <span className="text-xs text-slate-400 font-medium">
              Showing <strong className="text-slate-200">{data.length}</strong> of <strong className="text-slate-200">{totalItems}</strong> records
            </span>
          )}
        </div>

        {/* Right Tools: Column selection & Export */}
        <div className="flex items-center space-x-2">
          {onExportCSV && (
            <button
              onClick={onExportCSV}
              className="flex items-center space-x-1.5 px-3 py-1.5 rounded-xl bg-slate-900 border border-slate-800 text-xs font-semibold text-slate-300 hover:text-white hover:border-slate-700 transition"
              title="Export CSV"
            >
              <Download className="w-3.5 h-3.5 text-cyan-400" />
              <span>Export CSV</span>
            </button>
          )}

          {/* Column Visibility Selector Dropdown */}
          <div className="relative">
            <button
              onClick={() => setShowColumnToggle(!showColumnToggle)}
              className="flex items-center space-x-1.5 px-3 py-1.5 rounded-xl bg-slate-900 border border-slate-800 text-xs font-semibold text-slate-300 hover:text-white transition"
            >
              <Columns className="w-3.5 h-3.5 text-indigo-400" />
              <span>Columns</span>
            </button>

            {showColumnToggle && (
              <div className="absolute right-0 mt-2 w-48 glass-panel rounded-2xl p-3 shadow-2xl z-40 border border-slate-800 space-y-1">
                <p className="text-[10px] font-bold uppercase tracking-wider text-slate-500 mb-2">Toggle Visible Columns</p>
                {columns.map((col) => (
                  <label key={col.key} className="flex items-center space-x-2 text-xs text-slate-300 hover:text-white cursor-pointer py-1">
                    <input
                      type="checkbox"
                      checked={visibleColumns[col.key] !== false}
                      onChange={() => toggleColumn(col.key)}
                      className="rounded bg-slate-900 border-slate-800 text-cyan-500 focus:ring-0"
                    />
                    <span>{col.header}</span>
                  </label>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>

      {/* Table Component */}
      <div className="overflow-x-auto">
        <table className="w-full text-left text-xs border-collapse">
          <thead>
            <tr className="border-b border-slate-800 text-slate-400 uppercase tracking-wider font-semibold">
              {onSelectAll && (
                <th className="py-3 px-3 w-10">
                  <button onClick={onSelectAll} className="text-slate-400 hover:text-white">
                    {isAllSelected ? (
                      <CheckSquare className="w-4 h-4 text-cyan-400" />
                    ) : (
                      <Square className="w-4 h-4 text-slate-600" />
                    )}
                  </button>
                </th>
              )}
              {columns
                .filter((c) => visibleColumns[c.key] !== false)
                .map((col) => (
                  <th key={col.key} className="py-3 px-4">
                    <div
                      className={`flex items-center space-x-1.5 ${col.sortable ? 'cursor-pointer hover:text-white' : ''}`}
                      onClick={() => col.sortable && onSort && onSort(col.key)}
                    >
                      <span>{col.header}</span>
                      {col.sortable && <ArrowUpDown className="w-3 h-3 text-slate-500" />}
                    </div>
                  </th>
                ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-800/60">
            {isLoading ? (
              <tr>
                <td colSpan={columns.length + 1} className="py-12 text-center">
                  <div className="inline-block w-6 h-6 border-2 border-cyan-500/30 border-t-cyan-500 rounded-full animate-spin"></div>
                  <p className="text-xs text-slate-500 mt-2 font-medium">Fetching law enforcement database records...</p>
                </td>
              </tr>
            ) : data.length > 0 ? (
              data.map((row) => {
                const isSelected = selectedIds.includes(row.id);
                return (
                  <tr
                    key={row.id}
                    className={`hover:bg-slate-900/60 transition ${isSelected ? 'bg-cyan-950/30' : ''}`}
                  >
                    {onSelectRow && (
                      <td className="py-3 px-3">
                        <button onClick={() => onSelectRow(row.id)} className="text-slate-400 hover:text-white">
                          {isSelected ? (
                            <CheckSquare className="w-4 h-4 text-cyan-400" />
                          ) : (
                            <Square className="w-4 h-4 text-slate-600" />
                          )}
                        </button>
                      </td>
                    )}
                    {columns
                      .filter((c) => visibleColumns[c.key] !== false)
                      .map((col) => (
                        <td key={col.key} className="py-3 px-4 text-slate-200 font-medium">
                          {col.accessor(row)}
                        </td>
                      ))}
                  </tr>
                );
              })
            ) : (
              <tr>
                <td colSpan={columns.length + 1} className="py-12 text-center text-slate-500 font-medium">
                  No matching criminal records found.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>

      {/* Pagination Controls */}
      <div className="flex items-center justify-between pt-3 border-t border-slate-800/80 text-xs">
        <span className="text-slate-500">
          Page <strong className="text-slate-200">{currentPage}</strong> of <strong className="text-slate-200">{totalPages}</strong>
        </span>

        <div className="flex items-center space-x-2">
          <button
            onClick={() => onPageChange(currentPage - 1)}
            disabled={currentPage <= 1 || isLoading}
            className="p-1.5 rounded-xl bg-slate-900 border border-slate-800 text-slate-300 hover:text-white disabled:opacity-40 transition"
          >
            <ChevronLeft className="w-4 h-4" />
          </button>
          <button
            onClick={() => onPageChange(currentPage + 1)}
            disabled={currentPage >= totalPages || isLoading}
            className="p-1.5 rounded-xl bg-slate-900 border border-slate-800 text-slate-300 hover:text-white disabled:opacity-40 transition"
          >
            <ChevronRight className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );
}
