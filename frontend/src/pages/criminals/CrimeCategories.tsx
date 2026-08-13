import React, { useState } from 'react';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { Plus, Tag, Trash2, CheckCircle2, AlertCircle, Shield } from 'lucide-react';
import { criminalService } from '../../services/criminalService';
import { ConfirmationDialog } from '../../components/common/ConfirmationDialog';

export const CrimeCategories: React.FC = () => {
  const queryClient = useQueryClient();
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [deleteId, setDeleteId] = useState<number | null>(null);

  const { data: categories = [], isLoading } = useQuery({
    queryKey: ['categories'],
    queryFn: () => criminalService.getCategories(),
  });

  const createMutation = useMutation({
    mutationFn: (vars: { name: string; description?: string }) =>
      criminalService.createCategory(vars.name, vars.description),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['categories'] });
      setName('');
      setDescription('');
      setError(null);
    },
    onError: (err: any) => {
      setError(err.response?.data?.message || 'Failed to create category.');
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => criminalService.deleteCategory(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['categories'] });
      setDeleteId(null);
    },
  });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) {
      setError('Category name is required.');
      return;
    }
    createMutation.mutate({ name: name.trim(), description: description.trim() || undefined });
  };

  return (
    <div className="max-w-4xl mx-auto space-y-6 pb-12">
      <div>
        <h1 className="text-2xl font-extrabold text-slate-100">Crime Categories Management</h1>
        <p className="text-xs text-slate-400 mt-1">
          Configure penal code offense categories and crime classification tags.
        </p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
        {/* Left Form: Add New Category */}
        <div className="glass-panel p-6 rounded-3xl space-y-4 border border-slate-800 h-fit">
          <h3 className="text-sm font-bold text-slate-200 border-b border-slate-800 pb-2">
            Create Category
          </h3>

          {error && (
            <div className="p-3 rounded-xl bg-rose-500/10 border border-rose-500/20 text-rose-400 text-xs flex items-center space-x-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <form onSubmit={handleSubmit} className="space-y-4">
            <div>
              <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                Category Name
              </label>
              <input
                type="text"
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="e.g. Counter-Terrorism"
                className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wider mb-2">
                Description
              </label>
              <textarea
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Brief legal description..."
                className="w-full bg-slate-900 border border-slate-800 rounded-xl px-4 py-2.5 text-xs text-slate-100 focus:outline-none focus:border-cyan-500"
              />
            </div>

            <button
              type="submit"
              disabled={createMutation.isPending}
              className="w-full py-2.5 rounded-xl bg-cyan-500 text-slate-950 font-bold text-xs hover:bg-cyan-400 transition disabled:opacity-50 flex items-center justify-center space-x-2"
            >
              <Plus className="w-4 h-4" />
              <span>{createMutation.isPending ? 'Saving...' : 'Add Category'}</span>
            </button>
          </form>
        </div>

        {/* Right List: Existing Categories */}
        <div className="md:col-span-2 glass-panel p-6 rounded-3xl space-y-4 border border-slate-800">
          <h3 className="text-sm font-bold text-slate-200 border-b border-slate-800 pb-2">
            Active Offense Categories ({categories.length})
          </h3>

          {isLoading ? (
            <div className="py-8 text-center text-xs text-slate-500">Loading categories...</div>
          ) : (
            <div className="divide-y divide-slate-800/60">
              {categories.map((cat) => (
                <div key={cat.id} className="py-3 flex items-start justify-between group">
                  <div className="space-y-1">
                    <div className="flex items-center space-x-2">
                      <Tag className="w-3.5 h-3.5 text-cyan-400" />
                      <span className="font-bold text-sm text-slate-100">{cat.category_name}</span>
                    </div>
                    {cat.description && (
                      <p className="text-xs text-slate-400 pl-5 leading-relaxed">{cat.description}</p>
                    )}
                  </div>

                  <button
                    onClick={() => setDeleteId(cat.id)}
                    className="p-1.5 rounded-lg text-slate-500 hover:text-rose-400 hover:bg-rose-500/10 transition"
                    title="Delete Category"
                  >
                    <Trash2 className="w-4 h-4" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <ConfirmationDialog
        isOpen={deleteId !== null}
        title="Delete Crime Category"
        message="Are you sure you want to delete this category?"
        confirmLabel="Delete Category"
        variant="danger"
        isLoading={deleteMutation.isPending}
        onConfirm={() => deleteId && deleteMutation.mutate(deleteId)}
        onClose={() => setDeleteId(null)}
      />
    </div>
  );
};
