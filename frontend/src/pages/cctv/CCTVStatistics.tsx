import React from 'react';
import { useQuery } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import {
  Film,
  Layers,
  Users,
  ScanFace,
  Fingerprint,
  Database,
  Clock,
  HardDrive,
  BarChart3,
  TrendingUp,
} from 'lucide-react';
import { cctvService, CctvAnalytics, formatBytes } from '../../services/cctvService';

const STATUS_LABELS: Record<string, string> = {
  uploaded: 'Uploaded',
  queued: 'Queued',
  processing: 'Processing',
  paused: 'Paused',
  completed: 'Completed',
  failed: 'Failed',
  cancelled: 'Cancelled',
};

const STATUS_COLORS: Record<string, string> = {
  uploaded: 'bg-slate-700/40 text-slate-300',
  queued: 'bg-amber-500/10 text-amber-400',
  processing: 'bg-cyan-500/10 text-cyan-400',
  paused: 'bg-orange-500/10 text-orange-400',
  completed: 'bg-emerald-500/10 text-emerald-400',
  failed: 'bg-rose-500/10 text-rose-400',
  cancelled: 'bg-slate-600/30 text-slate-400',
};

export const CCTVStatistics: React.FC = () => {
  const navigate = useNavigate();

  const { data: analytics } = useQuery<CctvAnalytics>({
    queryKey: ['cctv-analytics'],
    queryFn: cctvService.getAnalytics,
  });

  const { data: videosPage } = useQuery({
    queryKey: ['cctv-videos-all-stats'],
    queryFn: () => cctvService.listVideos({ page: 1, size: 200 }),
  });

  const videos = videosPage?.items ?? [];
  const statusCounts = videos.reduce<Record<string, number>>((acc, v) => {
    acc[v.processing_status] = (acc[v.processing_status] || 0) + 1;
    return acc;
  }, {});
  const cameraCounts = videos.reduce<Record<string, number>>((acc, v) => {
    const key = v.camera_id || 'unassigned';
    acc[key] = (acc[key] || 0) + 1;
    return acc;
  }, {});
  const maxStatus = Math.max(1, ...Object.values(statusCounts));
  const maxCamera = Math.max(1, ...Object.values(cameraCounts));

  const cards: Array<{ label: string; value: string | number; icon: React.ReactNode; sub?: string }> = [
    { label: 'Total Videos', value: analytics?.total_videos ?? '–', icon: <Film className="w-4 h-4" /> },
    { label: 'Processed Videos', value: analytics?.processed_videos ?? '–', icon: <Layers className="w-4 h-4" />, sub: `${((analytics?.processed_videos ?? 0) / Math.max(1, analytics?.total_videos ?? 1)) * 100}% completion` },
    { label: 'Total Persons', value: analytics?.total_persons ?? '–', icon: <Users className="w-4 h-4" /> },
    { label: 'Total Faces', value: analytics?.total_faces ?? '–', icon: <ScanFace className="w-4 h-4" /> },
    { label: 'Embeddings', value: analytics?.total_embeddings ?? '–', icon: <Fingerprint className="w-4 h-4" /> },
    { label: 'Sampled Frames', value: analytics?.total_frames ?? '–', icon: <Database className="w-4 h-4" /> },
    { label: 'Avg Processing', value: analytics?.average_processing_seconds ? `${analytics.average_processing_seconds.toFixed(1)}s` : '–', icon: <Clock className="w-4 h-4" /> },
    { label: 'Storage Used', value: formatBytes(analytics?.storage_bytes ?? 0), icon: <HardDrive className="w-4 h-4" /> },
  ];

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-white tracking-tight">CCTV Statistics</h1>
        <p className="text-sm text-slate-400 mt-1">
          Aggregate analytics across the historical CCTV database.
        </p>
      </div>

      {/* KPI grid */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {cards.map((c) => (
          <div key={c.label} className="p-4 rounded-2xl bg-slate-900/70 border border-slate-800">
            <div className="flex items-center space-x-2 text-cyan-400 mb-2">
              {c.icon}
              <span className="text-[11px] uppercase tracking-widest text-slate-500">{c.label}</span>
            </div>
            <p className="text-2xl font-extrabold text-white">{c.value}</p>
            {c.sub && <p className="text-[11px] text-slate-500 mt-0.5">{c.sub}</p>}
          </div>
        ))}
      </div>

      <div className="grid lg:grid-cols-2 gap-6">
        {/* Status distribution */}
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <p className="text-xs uppercase tracking-widest text-slate-500 font-semibold mb-4 flex items-center space-x-2">
            <BarChart3 className="w-3.5 h-3.5 text-cyan-400" />
            <span>Processing status distribution</span>
          </p>
          <div className="space-y-3">
            {Object.entries(statusCounts).length === 0 && (
              <p className="text-sm text-slate-500">No recordings uploaded yet.</p>
            )}
            {Object.entries(statusCounts).map(([status, count]) => (
              <div key={status}>
                <div className="flex items-center justify-between text-xs mb-1">
                  <span className={`px-2 py-0.5 rounded-full font-bold border ${STATUS_COLORS[status] ?? STATUS_COLORS.uploaded}`}>
                    {STATUS_LABELS[status] ?? status}
                  </span>
                  <span className="text-slate-400 tabular-nums">{count}</span>
                </div>
                <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
                  <div
                    className="h-full bg-gradient-to-r from-cyan-400 to-indigo-500"
                    style={{ width: `${(count / maxStatus) * 100}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Per-camera distribution */}
        <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <p className="text-xs uppercase tracking-widest text-slate-500 font-semibold mb-4 flex items-center space-x-2">
            <TrendingUp className="w-3.5 h-3.5 text-cyan-400" />
            <span>Recordings per camera</span>
          </p>
          <div className="space-y-3">
            {Object.entries(cameraCounts).length === 0 && (
              <p className="text-sm text-slate-500">No recordings uploaded yet.</p>
            )}
            {Object.entries(cameraCounts).map(([camera, count]) => (
              <div key={camera}>
                <div className="flex items-center justify-between text-xs mb-1">
                  <span className="text-slate-300 font-semibold truncate">{camera}</span>
                  <span className="text-slate-400 tabular-nums">{count}</span>
                </div>
                <div className="h-2 rounded-full bg-slate-800 overflow-hidden">
                  <div
                    className="h-full bg-gradient-to-r from-teal-400 to-emerald-400"
                    style={{ width: `${(count / maxCamera) * 100}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Recent recordings */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 overflow-hidden">
        <p className="px-5 pt-5 text-xs uppercase tracking-widest text-slate-500 font-semibold">Recent recordings</p>
        <table className="w-full text-sm mt-2">
          <thead>
            <tr className="text-left text-[11px] uppercase tracking-widest text-slate-500 border-b border-slate-800">
              <th className="px-5 py-2">Recording</th>
              <th className="px-4 py-2">Camera</th>
              <th className="px-4 py-2">Faces</th>
              <th className="px-4 py-2">Status</th>
            </tr>
          </thead>
          <tbody>
            {videos.slice(0, 10).map((v) => (
              <tr
                key={v.id}
                onClick={() => navigate(`/cctv-history/videos/${v.id}`)}
                className="border-b border-slate-800/60 last:border-0 hover:bg-slate-800/20 cursor-pointer"
              >
                <td className="px-5 py-2.5 text-slate-200 truncate max-w-[280px]">
                  {v.original_name || v.filename}
                </td>
                <td className="px-4 py-2.5 text-slate-400">{v.camera_id || '–'}</td>
                <td className="px-4 py-2.5 text-slate-400 tabular-nums">{v.face_count}</td>
                <td className="px-4 py-2.5">
                  <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${STATUS_COLORS[v.processing_status] ?? STATUS_COLORS.uploaded}`}>
                    {STATUS_LABELS[v.processing_status] ?? v.processing_status}
                  </span>
                </td>
              </tr>
            ))}
            {videos.length === 0 && (
              <tr>
                <td colSpan={4} className="px-5 py-6 text-center text-slate-500 text-sm">No recordings yet.</td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
};