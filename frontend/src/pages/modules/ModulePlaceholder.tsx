import React from 'react';
import { Shield, Layers, Code2, ArrowRight } from 'lucide-react';

interface ModulePlaceholderProps {
  title: string;
  description: string;
  badge: string;
  features: string[];
}

export const ModulePlaceholder: React.FC<ModulePlaceholderProps> = ({
  title,
  description,
  badge,
  features
}) => {
  return (
    <div className="space-y-6 max-w-5xl mx-auto pb-10">
      <div className="glass-panel p-6 md:p-8 rounded-3xl space-y-4 border border-slate-800">
        <div className="flex items-center justify-between">
          <span className="px-3 py-1 rounded-full text-xs font-bold bg-cyan-500/10 text-cyan-400 border border-cyan-500/20 uppercase tracking-wider">
            {badge}
          </span>
          <span className="text-xs text-slate-500 font-mono">Sprint 1 Architecture Ready</span>
        </div>

        <div>
          <h1 className="text-2xl md:text-3xl font-extrabold text-slate-100">{title}</h1>
          <p className="text-sm text-slate-400 mt-1 max-w-2xl leading-relaxed">{description}</p>
        </div>
      </div>

      <div className="glass-panel p-6 md:p-8 rounded-3xl space-y-4 border border-slate-800">
        <h3 className="font-bold text-base text-slate-100 flex items-center space-x-2">
          <Layers className="w-5 h-5 text-cyan-400" />
          <span>Planned Architecture & Contracts</span>
        </h3>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 pt-2">
          {features.map((feat, idx) => (
            <div key={idx} className="p-4 bg-slate-900/60 rounded-2xl border border-slate-800/80 flex items-start space-x-3">
              <div className="w-6 h-6 rounded-lg bg-cyan-500/10 border border-cyan-500/20 text-cyan-400 flex items-center justify-center font-bold text-xs shrink-0 mt-0.5">
                {idx + 1}
              </div>
              <p className="text-xs text-slate-300 font-medium leading-relaxed">{feat}</p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
