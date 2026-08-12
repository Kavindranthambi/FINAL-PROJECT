import React from 'react';
import { Link } from 'react-router-dom';
import { ShieldAlert, ArrowLeft } from 'lucide-react';

export const NotFound: React.FC = () => {
  return (
    <div className="min-h-screen bg-slate-950 bg-grid-pattern flex items-center justify-center p-4">
      <div className="text-center space-y-6 max-w-md glass-panel p-8 rounded-3xl border border-slate-800 shadow-2xl">
        <div className="w-16 h-16 mx-auto rounded-3xl bg-rose-500/10 border border-rose-500/20 flex items-center justify-center text-rose-400">
          <ShieldAlert className="w-8 h-8" />
        </div>

        <div>
          <h1 className="text-6xl font-extrabold text-slate-100 font-mono tracking-wider">404</h1>
          <h2 className="text-lg font-bold text-slate-300 mt-2">Restricted Access / Page Not Found</h2>
          <p className="text-xs text-slate-400 mt-2 leading-relaxed">
            The security module or requested page route does not exist or has been restricted by system access policies.
          </p>
        </div>

        <Link
          to="/dashboard"
          className="inline-flex items-center space-x-2 px-6 py-3 rounded-xl bg-cyan-500 text-slate-950 font-bold text-xs hover:bg-cyan-400 transition"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Return to Dashboard</span>
        </Link>
      </div>
    </div>
  );
};
