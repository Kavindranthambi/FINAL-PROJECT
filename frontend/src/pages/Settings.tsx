import React from 'react';
import { Settings as SettingsIcon, Shield, Bell, Moon, Database, Key } from 'lucide-react';
import { useThemeStore } from '../store/useThemeStore';

export const Settings: React.FC = () => {
  const { isDarkMode, toggleTheme } = useThemeStore();

  return (
    <div className="max-w-4xl mx-auto space-y-6 pb-12">
      <div>
        <h1 className="text-2xl font-bold text-slate-100">System & Security Settings</h1>
        <p className="text-xs text-slate-400 mt-1">
          Configure security policy parameters, interface preferences, and API telemetry endpoints.
        </p>
      </div>

      <div className="glass-panel p-6 md:p-8 rounded-3xl space-y-6">
        {/* Section 1: Display & Theme */}
        <div className="space-y-4 pb-6 border-b border-slate-800">
          <div className="flex items-center space-x-2">
            <Moon className="w-5 h-5 text-amber-400" />
            <h3 className="font-bold text-base text-slate-100">Appearance & Dark Mode</h3>
          </div>

          <div className="flex items-center justify-between p-4 bg-slate-900/60 rounded-2xl border border-slate-800">
            <div>
              <p className="text-sm font-semibold text-slate-200">Enterprise Dark Interface</p>
              <p className="text-xs text-slate-400">High-contrast dark mode tailored for surveillance operation centers.</p>
            </div>

            <button
              onClick={toggleTheme}
              className={`px-4 py-2 rounded-xl text-xs font-bold transition ${
                isDarkMode ? 'bg-cyan-500/20 text-cyan-400 border border-cyan-500/30' : 'bg-slate-800 text-slate-300'
              }`}
            >
              {isDarkMode ? 'Dark Theme Enabled' : 'Light Theme Enabled'}
            </button>
          </div>
        </div>

        {/* Section 2: Security & Authentication Rules */}
        <div className="space-y-4 pb-6 border-b border-slate-800">
          <div className="flex items-center space-x-2">
            <Shield className="w-5 h-5 text-cyan-400" />
            <h3 className="font-bold text-base text-slate-100">Authentication & Session Rules</h3>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div className="p-4 bg-slate-900/60 rounded-2xl border border-slate-800">
              <p className="text-xs font-semibold text-slate-300 uppercase tracking-wider mb-1">JWT Access Expiration</p>
              <p className="text-lg font-bold text-cyan-400">60 Minutes</p>
              <p className="text-[11px] text-slate-500 mt-1">Configured in backend environment variables</p>
            </div>

            <div className="p-4 bg-slate-900/60 rounded-2xl border border-slate-800">
              <p className="text-xs font-semibold text-slate-300 uppercase tracking-wider mb-1">Refresh Token Window</p>
              <p className="text-lg font-bold text-indigo-400">7 Days (Auto Revoke)</p>
              <p className="text-[11px] text-slate-500 mt-1">Database-backed token rotation</p>
            </div>
          </div>
        </div>

        {/* Section 3: API & Database Info */}
        <div className="space-y-4">
          <div className="flex items-center space-x-2">
            <Database className="w-5 h-5 text-emerald-400" />
            <h3 className="font-bold text-base text-slate-100">Database & Endpoint Telemetry</h3>
          </div>

          <div className="p-4 bg-slate-900/60 rounded-2xl border border-slate-800 space-y-2 text-xs">
            <div className="flex justify-between py-1 border-b border-slate-800/60">
              <span className="text-slate-400">API Documentation (OpenAPI / Swagger):</span>
              <a href="http://localhost:8000/docs" target="_blank" rel="noreferrer" className="text-cyan-400 font-semibold underline">
                http://localhost:8000/docs
              </a>
            </div>
            <div className="flex justify-between py-1 border-b border-slate-800/60">
              <span className="text-slate-400">Database Engine:</span>
              <span className="text-slate-200 font-mono">PostgreSQL / SQLite ORM (SQLAlchemy 2.0)</span>
            </div>
            <div className="flex justify-between py-1">
              <span className="text-slate-400">Sprint 1 Status:</span>
              <span className="text-emerald-400 font-semibold">Software Architecture Complete</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
