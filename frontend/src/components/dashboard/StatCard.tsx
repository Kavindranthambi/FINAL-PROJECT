import React from 'react';
import {
  Users,
  Briefcase,
  BellRing,
  Film,
  Camera,
  FileText,
  Search,
  Target,
  Activity,
  TrendingUp,
  TrendingDown,
  AlertCircle
} from 'lucide-react';
import { DashboardCard } from '../../types';

interface StatCardProps {
  card: DashboardCard;
}

const iconMap: Record<string, React.ElementType> = {
  Users,
  Briefcase,
  BellRing,
  Film,
  Camera,
  FileText,
  Search,
  Target,
  Activity
};

export const StatCard: React.FC<StatCardProps> = ({ card }) => {
  const IconComponent = iconMap[card.icon] || Activity;

  const getTrendStyle = (type: string) => {
    switch (type) {
      case 'up':
        return {
          badge: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20',
          icon: TrendingUp
        };
      case 'down':
        return {
          badge: 'bg-rose-500/10 text-rose-400 border-rose-500/20',
          icon: TrendingDown
        };
      case 'warning':
        return {
          badge: 'bg-amber-500/10 text-amber-400 border-amber-500/20',
          icon: AlertCircle
        };
      default:
        return {
          badge: 'bg-slate-800 text-slate-400 border-slate-700',
          icon: TrendingUp
        };
    }
  };

  const trendConfig = getTrendStyle(card.trend_type);
  const TrendIcon = trendConfig.icon;

  return (
    <div className="glass-panel-interactive p-5 rounded-2xl flex flex-col justify-between relative overflow-hidden group">
      {/* Decorative background glow */}
      <div className="absolute -right-6 -top-6 w-24 h-24 bg-cyan-500/10 rounded-full blur-2xl group-hover:bg-cyan-500/20 transition-all"></div>

      <div>
        <div className="flex items-center justify-between mb-3">
          <span className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            {card.title}
          </span>
          <div className="w-10 h-10 rounded-xl bg-slate-900/90 border border-slate-800 flex items-center justify-center text-cyan-400 group-hover:scale-110 group-hover:border-cyan-500/40 transition">
            <IconComponent className="w-5 h-5" />
          </div>
        </div>

        <div className="flex items-baseline space-x-2 mb-2">
          <span className="text-2xl md:text-3xl font-extrabold text-white tracking-tight">
            {card.value.toLocaleString()}
          </span>
          {card.unit && <span className="text-xs font-medium text-slate-400">{card.unit}</span>}
        </div>
      </div>

      <div className="flex items-center justify-between pt-2 border-t border-slate-800/60">
        <span className="text-[11px] text-slate-500 truncate max-w-[150px]" title={card.description}>
          {card.description}
        </span>
        <div className={`flex items-center space-x-1 text-[11px] font-semibold px-2 py-0.5 rounded-full border ${trendConfig.badge}`}>
          <TrendIcon className="w-3 h-3" />
          <span>{card.trend}</span>
        </div>
      </div>
    </div>
  );
};
