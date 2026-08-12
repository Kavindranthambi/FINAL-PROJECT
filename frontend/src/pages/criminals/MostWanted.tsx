import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { ShieldAlert, AlertTriangle, Search, Filter } from 'lucide-react';
import { criminalService } from '../../services/criminalService';
import { CriminalCard } from '../../components/criminals/CriminalCard';
import { CardSkeleton } from '../../components/common/Skeleton';

export const MostWanted: React.FC = () => {
  const { data, isLoading } = useQuery({
    queryKey: ['mostWantedCriminals'],
    queryFn: () =>
      criminalService.getCriminals({
        danger_level: 'Extreme',
        arrest_status: 'WANTED',
        size: 50,
      }),
  });

  return (
    <div className="space-y-6 pb-12">
      {/* Header Banner */}
      <div className="glass-panel p-6 md:p-8 rounded-3xl border border-rose-500/30 relative overflow-hidden space-y-2 bg-gradient-to-r from-rose-950/40 via-slate-950 to-slate-950">
        <div className="flex items-center space-x-2">
          <span className="px-3 py-1 rounded-full text-[10px] font-black uppercase tracking-widest bg-rose-500 text-white shadow-lg shadow-rose-500/30">
            HIGH-PRIORITY FUGITIVES
          </span>
          <span className="text-xs text-rose-400 font-semibold font-mono">FEDERAL WATCHLIST</span>
        </div>
        <h1 className="text-2xl md:text-3xl font-extrabold text-white tracking-tight">
          Most Wanted Criminal Register
        </h1>
        <p className="text-xs text-slate-400 max-w-2xl leading-relaxed">
          High-risk armed fugitives and extreme danger offenders actively sought by tactical response units.
        </p>
      </div>

      {/* Grid Display */}
      {isLoading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
          {Array.from({ length: 8 }).map((_, i) => (
            <CardSkeleton key={i} />
          ))}
        </div>
      ) : data?.items.length === 0 ? (
        <div className="glass-panel p-12 rounded-3xl text-center space-y-3 border border-slate-800">
          <ShieldAlert className="w-10 h-10 text-emerald-400 mx-auto" />
          <h3 className="text-base font-bold text-slate-200">No Active Extreme Danger Fugitives</h3>
          <p className="text-xs text-slate-400">All high-risk targets are currently in custody or neutralized.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
          {data?.items.map((criminal) => (
            <CriminalCard key={criminal.id} criminal={criminal} />
          ))}
        </div>
      )}
    </div>
  );
};
