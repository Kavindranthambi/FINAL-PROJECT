import React from 'react';

export const CardSkeleton: React.FC = () => {
  return (
    <div className="glass-panel p-5 rounded-2xl animate-pulse flex flex-col justify-between h-36">
      <div className="flex items-center justify-between">
        <div className="h-4 bg-slate-800 rounded w-1/2"></div>
        <div className="h-10 w-10 bg-slate-800 rounded-xl"></div>
      </div>
      <div>
        <div className="h-8 bg-slate-800 rounded w-1/3 mb-2"></div>
        <div className="h-3 bg-slate-800/60 rounded w-3/4"></div>
      </div>
    </div>
  );
};

export const TableSkeleton: React.FC = () => {
  return (
    <div className="glass-panel p-6 rounded-2xl animate-pulse space-y-4">
      <div className="h-6 bg-slate-800 rounded w-1/4 mb-4"></div>
      <div className="space-y-3">
        {[1, 2, 3, 4, 5].map((i) => (
          <div key={i} className="h-12 bg-slate-800/50 rounded-xl flex items-center justify-between px-4">
            <div className="h-4 bg-slate-700 rounded w-1/4"></div>
            <div className="h-4 bg-slate-700 rounded w-1/6"></div>
            <div className="h-4 bg-slate-700 rounded w-1/5"></div>
            <div className="h-6 bg-slate-700 rounded-full w-16"></div>
          </div>
        ))}
      </div>
    </div>
  );
};
