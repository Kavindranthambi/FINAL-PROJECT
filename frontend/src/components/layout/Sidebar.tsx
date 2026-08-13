import React from 'react';
import { NavLink, useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  Eye,
  Video,
  Search,
  BarChart3,
  Camera,
  Database,
  FileText,
  Settings,
  LogOut,
  Shield,
  Radio
} from 'lucide-react';
import { useAuthStore } from '../../store/useAuthStore';
import { authService } from '../../services/authService';

export const Sidebar: React.FC = () => {
  const navigate = useNavigate();
  const { refreshToken, logout, user } = useAuthStore();

  const handleLogout = async () => {
    try {
      if (refreshToken) {
        await authService.logout(refreshToken);
      }
    } catch {
      // Ignore network errors on logout
    } finally {
      logout();
      navigate('/login');
    }
  };

  const navItems = [
    { label: 'Dashboard', path: '/dashboard', icon: LayoutDashboard, badge: null },
    { label: 'Witness Module', path: '/witness', icon: Eye, badge: 'New' },
    { label: 'Historical CCTV', path: '/cctv-history', icon: Video, badge: '3.5k' },
    { label: 'Face Search', path: '/cctv-history/search', icon: Search, badge: null },
    { label: 'CCTV Statistics', path: '/cctv-history/statistics', icon: BarChart3, badge: null },
    { label: 'Live Camera', path: '/live-camera', icon: Camera, badge: '42 Live', badgeColor: 'bg-emerald-500/20 text-emerald-400 border-emerald-500/30' },
    { label: 'Criminal Database', path: '/criminal-db', icon: Database, badge: '4.8k' },
    { label: 'Reports', path: '/reports', icon: FileText, badge: '7' },
    { label: 'Settings', path: '/settings', icon: Settings, badge: null },
  ];

  return (
    <aside className="w-64 bg-slate-950 border-r border-slate-800/80 flex flex-col justify-between h-screen sticky top-0 shrink-0">
      {/* Brand Header */}
      <div>
        <div className="h-16 px-6 border-b border-slate-800/80 flex items-center space-x-3">
          <div className="w-9 h-9 rounded-xl bg-gradient-to-tr from-cyan-500 to-indigo-600 flex items-center justify-center shadow-lg shadow-cyan-500/20 border border-cyan-400/30">
            <Shield className="w-5 h-5 text-white" />
          </div>
          <div>
            <h1 className="font-extrabold text-base tracking-wider bg-gradient-to-r from-cyan-400 via-indigo-300 to-white bg-clip-text text-transparent">
              THIRD EYE
            </h1>
            <p className="text-[10px] uppercase tracking-widest text-slate-400 font-semibold">
              Security System
            </p>
          </div>
        </div>

        {/* Live Status Widget */}
        <div className="mx-4 my-4 p-3 rounded-xl bg-slate-900/80 border border-slate-800 flex items-center justify-between">
          <div className="flex items-center space-x-2">
            <span className="relative flex h-2.5 w-2.5">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
              <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-emerald-500"></span>
            </span>
            <span className="text-xs font-semibold text-slate-300">System Online</span>
          </div>
          <Radio className="w-3.5 h-3.5 text-cyan-400 animate-pulse" />
        </div>

        {/* Navigation Menu */}
        <nav className="px-3 space-y-1">
          {navItems.map((item) => {
            const Icon = item.icon;
            return (
              <NavLink
                key={item.path}
                to={item.path}
                className={({ isActive }) =>
                  `flex items-center justify-between px-3 py-2.5 rounded-xl text-xs font-medium transition-all duration-200 group ${
                    isActive
                      ? 'bg-gradient-to-r from-cyan-500/20 to-indigo-500/10 text-cyan-400 border border-cyan-500/30 shadow-md shadow-cyan-500/5'
                      : 'text-slate-400 hover:text-slate-200 hover:bg-slate-900/60'
                  }`
                }
              >
                <div className="flex items-center space-x-3">
                  <Icon className="w-4 h-4 transition-transform group-hover:scale-110" />
                  <span>{item.label}</span>
                </div>
                {item.badge && (
                  <span
                    className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${
                      item.badgeColor || 'bg-slate-800 text-slate-300 border-slate-700'
                    }`}
                  >
                    {item.badge}
                  </span>
                )}
              </NavLink>
            );
          })}
        </nav>
      </div>

      {/* Footer / User & Logout */}
      <div className="p-4 border-t border-slate-800/80 bg-slate-950/60">
        <div className="p-3 rounded-xl bg-slate-900/60 border border-slate-800/80 mb-3 flex items-center justify-between">
          <div className="truncate pr-2">
            <p className="text-xs font-semibold text-slate-200 truncate">{user?.username || 'Investigator'}</p>
            <p className="text-[10px] text-cyan-400 font-medium truncate">{user?.role || 'Investigator'}</p>
          </div>
          <span className="w-2 h-2 rounded-full bg-cyan-400"></span>
        </div>

        <button
          onClick={handleLogout}
          className="w-full flex items-center justify-center space-x-2 px-3 py-2.5 rounded-xl text-xs font-semibold text-rose-400 bg-rose-500/10 border border-rose-500/20 hover:bg-rose-500/20 transition group"
        >
          <LogOut className="w-4 h-4 transition-transform group-hover:-translate-x-0.5" />
          <span>Logout</span>
        </button>
      </div>
    </aside>
  );
};
