import React, { useCallback, useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  UploadCloud,
  Play,
  Pause,
  X,
  Trash2,
  Search,
  Film,
  Users,
  ScanFace,
  Layers,
  Loader2,
  Camera,
} from 'lucide-react';
import {
  cctvService,
  VideoRecord,
  STATUS_META,
  formatBytes,
  formatDuration,
  CctvAnalytics,
} from '../../services/cctvService';

type UploadOutcome = { success: boolean; filename: string; video_id?: number; error?: string };

type PendingUpload = {
  id: string;
  file: File;
  status: 'queued' | 'uploading' | 'done' | 'cancelled' | 'error';
  sent: number;
  total: number;
  error?: string;
  controller?: { cancel: () => void };
};

const ACTIVE = ['queued', 'processing', 'paused'];

const uid = () => Math.random().toString(36).slice(2) + Date.now().toString(36);

export const HistoricalCCTV: React.FC = () => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [uploads, setUploads] = useState<PendingUpload[]>([]);
  const [dragging, setDragging] = useState(false);
  const [cameraId, setCameraId] = useState('');
  const [statusFilter, setStatusFilter] = useState('');
  const fileInputRef = useRef<HTMLInputElement>(null);

  const { data: videos, isLoading } = useQuery({
    queryKey: ['cctv-videos', statusFilter],
    queryFn: () => cctvService.listVideos({ page: 1, size: 50, status: statusFilter || undefined }),
  });

  const { data: analytics } = useQuery({
    queryKey: ['cctv-analytics'],
    queryFn: cctvService.getAnalytics,
  });

  const uploadMutation = useMutation<UploadOutcome[], Error, PendingUpload[]>({
    mutationFn: async (items: PendingUpload[]) => {
      const outcomes: UploadOutcome[] = [];
      await Promise.all(
        items.map(async (item) => {
          const controller = cctvService.uploadChunked(
            item.file,
            cameraId || undefined,
            true,
            8 * 1024 * 1024,
            (sent, total) =>
              setUploads((prev) =>
                prev.map((u) => (u.id === item.id ? { ...u, sent, total } : u)),
              ),
          );
          setUploads((prev) =>
            prev.map((u) => (u.id === item.id ? { ...u, status: 'uploading', controller } : u)),
          );
          try {
            const result = await controller.promise;
            outcomes.push({ success: true, filename: item.file.name, video_id: result.video_id });
            setUploads((prev) =>
              prev.map((u) => (u.id === item.id ? { ...u, status: 'done' } : u)),
            );
          } catch (err) {
            outcomes.push({ success: false, filename: item.file.name, error: (err as Error).message });
            setUploads((prev) =>
              prev.map((u) =>
                u.id === item.id
                  ? { ...u, status: 'error', error: (err as Error).message }
                  : u,
              ),
            );
          }
        }),
      );
      return outcomes;
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['cctv-videos'] });
      queryClient.invalidateQueries({ queryKey: ['cctv-analytics'] });
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: number) => cctvService.deleteVideo(id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['cctv-videos'] });
      queryClient.invalidateQueries({ queryKey: ['cctv-analytics'] });
    },
  });

  const controlMutation = useMutation({
    mutationFn: ({ id, action }: { id: number; action: 'process' | 'pause' | 'resume' | 'cancel' }) => {
      const map = {
        process: cctvService.startProcessing,
        pause: cctvService.pause,
        resume: cctvService.resume,
        cancel: cctvService.cancel,
      };
      return map[action](id);
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['cctv-videos'] }),
  });

  // Poll active jobs every 2.5s
  const poll = useCallback(() => {
    const items = videos?.items ?? [];
    const hasActive = items.some((v) => ACTIVE.includes(v.processing_status));
    return hasActive
      ? setInterval(() => {
          queryClient.invalidateQueries({ queryKey: ['cctv-videos', statusFilter] });
        }, 2500)
      : undefined;
  }, [videos, queryClient, statusFilter]);

  useEffect(() => {
    const timer = poll();
    return () => {
      if (timer) clearInterval(timer);
    };
  }, [poll]);

  const handleFiles = useCallback((files: FileList | File[]) => {
    const list = Array.from(files);
    if (!list.length) return;
    setUploads((prev) => [
      ...prev,
      ...list.map((file) => ({
        id: uid(),
        file,
        status: 'queued' as const,
        sent: 0,
        total: file.size,
      })),
    ]);
  }, []);

  const startUploads = () => {
    const queued = uploads.filter((u) => u.status === 'queued');
    if (!queued.length) return;
    uploadMutation.mutate(queued);
  };

  const cancelUpload = (item: PendingUpload) => {
    item.controller?.cancel();
    setUploads((prev) =>
      prev.map((u) => (u.id === item.id ? { ...u, status: 'cancelled' } : u)),
    );
  };

  const clearFinished = () => {
    setUploads((prev) => prev.filter((u) => u.status === 'queued' || u.status === 'uploading'));
  };

  const stats: Array<{ label: string; value: number | string; icon: React.ReactNode }> = [
    { label: 'Total Videos', value: analytics?.total_videos ?? '–', icon: <Film className="w-4 h-4" /> },
    { label: 'Processed', value: analytics?.processed_videos ?? '–', icon: <Layers className="w-4 h-4" /> },
    { label: 'Persons Tracked', value: analytics?.total_persons ?? '–', icon: <Users className="w-4 h-4" /> },
    { label: 'Faces Extracted', value: analytics?.total_faces ?? '–', icon: <ScanFace className="w-4 h-4" /> },
    { label: 'Storage', value: formatBytes(analytics?.storage_bytes ?? 0), icon: <Film className="w-4 h-4" /> },
  ];

  return (
    <div className="p-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-extrabold text-white tracking-tight">Historical CCTV Analytics</h1>
          <p className="text-sm text-slate-400 mt-1">
            Upload recordings, extract faces, track persons and query a searchable forensic timeline.
          </p>
        </div>
      </div>

      {/* Analytics strip */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
        {stats.map((s) => (
          <div key={s.label} className="p-4 rounded-2xl bg-slate-900/70 border border-slate-800">
            <div className="flex items-center space-x-2 text-cyan-400 mb-2">{s.icon}<span className="text-[11px] uppercase tracking-widest text-slate-500">{s.label}</span></div>
            <p className="text-xl font-extrabold text-white">{s.value}</p>
          </div>
        ))}
      </div>

      {/* Upload card */}
      <div className="rounded-2xl bg-gradient-to-br from-slate-900 to-slate-950 border border-slate-800 p-6">
        <div className="flex flex-col md:flex-row md:items-end gap-4">
          <div className="flex-1">
            <label className="block text-xs font-semibold text-slate-400 uppercase tracking-wider mb-2">Camera Identifier (optional)</label>
            <input
              value={cameraId}
              onChange={(e) => setCameraId(e.target.value)}
              placeholder="e.g. CAM-01-HQ-ENTRANCE"
              className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-200 placeholder-slate-600 outline-none focus:border-cyan-500/60"
            />
          </div>
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              handleFiles(e.dataTransfer.files);
            }}
            onClick={() => fileInputRef.current?.click()}
            className={`flex-1 border-2 border-dashed rounded-xl p-4 text-center cursor-pointer transition ${
              dragging
                ? 'border-cyan-400/70 bg-cyan-500/10'
                : 'border-slate-700 bg-slate-950/50 hover:border-cyan-500/40'
            }`}
          >
            <UploadCloud className="w-8 h-8 text-cyan-400 mx-auto mb-1" />
            <p className="text-sm font-semibold text-slate-200">Drag & drop recordings here</p>
            <p className="text-[11px] text-slate-500 mt-0.5">
              mp4 · avi · mov · mkv — multi-select supported · resumable chunked upload for large files
            </p>
            <input
              ref={fileInputRef}
              type="file"
              accept=".mp4,.avi,.mov,.mkv,video/mp4,video/x-msvideo,video/quicktime"
              multiple
              className="hidden"
              onChange={(e) => {
                handleFiles(e.target.files ?? []);
                e.target.value = '';
              }}
            />
          </div>
        </div>

        {uploads.length > 0 && (
          <div className="mt-4 space-y-2">
            {uploads.map((item) => {
              const pct = item.total ? Math.round((item.sent / item.total) * 100) : 0;
              const active = item.status === 'uploading';
              return (
                <div key={item.id} className="rounded-xl border border-slate-800 bg-slate-950/60 px-3 py-2">
                  <div className="flex items-center justify-between gap-3">
                    <p className="text-xs font-semibold text-slate-200 truncate">{item.file.name}</p>
                    <div className="flex items-center space-x-2 shrink-0">
                      {item.status === 'done' && (
                        <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-400 border border-emerald-500/30">DONE</span>
                      )}
                      {item.status === 'cancelled' && (
                        <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-slate-600/30 text-slate-400 border border-slate-600/40">CANCELLED</span>
                      )}
                      {item.status === 'error' && (
                        <span className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-rose-500/15 text-rose-400 border border-rose-500/30">FAILED</span>
                      )}
                      {active && (
                        <button onClick={() => cancelUpload(item)} className="text-[10px] font-bold px-2 py-0.5 rounded-full bg-rose-500/10 text-rose-400 border border-rose-500/30 hover:bg-rose-500/20 transition">
                          Cancel
                        </button>
                      )}
                      <span className="text-[11px] text-slate-500 tabular-nums">
                        {item.status === 'done' ? formatBytes(item.total) : `${active ? formatBytes(item.sent) : '0 B'} / ${formatBytes(item.total)}`}
                      </span>
                    </div>
                  </div>
                  {active && (
                    <div className="mt-1.5 h-1.5 rounded-full bg-slate-800 overflow-hidden">
                      <div
                        className="h-full bg-gradient-to-r from-cyan-400 to-indigo-500 transition-all"
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  )}
                  {item.status === 'error' && item.error && (
                    <p className="mt-1 text-[10px] text-rose-400 truncate">{item.error}</p>
                  )}
                </div>
              );
            })}
            <div className="flex items-center space-x-2 pt-1">
              <button
                onClick={startUploads}
                disabled={uploadMutation.isPending || uploads.some((u) => u.status === 'uploading')}
                className="flex-1 px-4 py-2 rounded-xl text-sm font-bold text-slate-950 bg-gradient-to-r from-cyan-400 to-teal-400 hover:from-cyan-300 hover:to-teal-300 disabled:opacity-40 transition"
              >
                {uploadMutation.isPending || uploads.some((u) => u.status === 'uploading')
                  ? 'Uploading…'
                  : `Start upload · ${uploads.filter((u) => u.status === 'queued').length} pending file(s)`}
              </button>
              <button
                onClick={clearFinished}
                disabled={!uploads.some((u) => u.status === 'done' || u.status === 'error' || u.status === 'cancelled')}
                className="shrink-0 px-3 py-2 rounded-xl text-xs font-semibold text-slate-400 border border-slate-700 hover:text-rose-400 hover:border-rose-600/50 disabled:opacity-40 transition"
              >
                Clear finished
              </button>
            </div>
          </div>
        )}
        {uploadMutation.isError && (
          <p className="mt-3 text-xs text-rose-400">
            Upload failed: {(uploadMutation.error as Error)?.message ?? 'unknown error'}
          </p>
        )}
      </div>

      {/* Filter chips */}
      <div className="flex flex-wrap items-center gap-2">
        {['', 'queued', 'processing', 'completed', 'failed'].map((s) => (
          <button
            key={s || 'all'}
            onClick={() => setStatusFilter(s)}
            className={`px-3 py-1.5 rounded-full text-xs font-semibold border transition ${
              statusFilter === s
                ? 'bg-cyan-500/20 text-cyan-300 border-cyan-500/40'
                : 'bg-slate-900/60 text-slate-400 border-slate-800 hover:text-slate-200'
            }`}
          >
            {s === '' ? 'All' : s}
          </button>
        ))}
      </div>

      {/* Video table */}
      <div className="rounded-2xl border border-slate-800 overflow-hidden bg-slate-900/40">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-[11px] uppercase tracking-widest text-slate-500 border-b border-slate-800">
              <th className="px-4 py-3">Recording</th>
              <th className="px-4 py-3">Camera</th>
              <th className="px-4 py-3">Specs</th>
              <th className="px-4 py-3">Status</th>
              <th className="px-4 py-3">Extracted</th>
              <th className="px-4 py-3 text-right">Actions</th>
            </tr>
          </thead>
          <tbody>
            {isLoading && (
              <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-500 text-sm">Loading recordings…</td></tr>
            )}
            {!isLoading && (!videos?.items || videos.items.length === 0) && (
              <tr><td colSpan={6} className="px-4 py-8 text-center text-slate-500 text-sm">No recordings yet. Upload a CCTV file to begin.</td></tr>
            )}
            {videos?.items.map((v) => (
              <Row
                key={v.id}
                video={v}
                onOpen={() => navigate(`/cctv-history/videos/${v.id}`)}
                onControl={(action) => controlMutation.mutate({ id: v.id, action })}
                onDelete={() => {
                  if (window.confirm(`Delete recording "${v.filename}" and all extracted analysis?`)) {
                    deleteMutation.mutate(v.id);
                  }
                }}
                busy={controlMutation.isPending}
              />
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
};

const Row: React.FC<{
  video: VideoRecord;
  onOpen: () => void;
  onControl: (action: 'process' | 'pause' | 'resume' | 'cancel') => void;
  onDelete: () => void;
  busy: boolean;
}> = ({ video, onOpen, onControl, onDelete, busy }) => {
  const meta = STATUS_META[video.processing_status] ?? STATUS_META.uploaded;
  const isActive = ACTIVE.includes(video.processing_status);
  return (
    <tr className="border-b border-slate-800/60 last:border-0 hover:bg-slate-800/20 cursor-pointer" onClick={onOpen}>
      <td className="px-4 py-3">
        <p className="font-semibold text-slate-200 flex items-center space-x-2">
          <Camera className="w-4 h-4 text-cyan-500 shrink-0" />
          <span className="truncate max-w-[220px]">{video.original_name || video.filename}</span>
        </p>
        <p className="text-[11px] text-slate-500 mt-0.5">
          {video.created_at ? new Date(video.created_at).toLocaleString() : '–'} · {formatBytes(video.file_size)}
        </p>
      </td>
      <td className="px-4 py-3 text-slate-300">{video.camera_id || '–'}</td>
      <td className="px-4 py-3 text-slate-300">
        <p>{formatDuration(video.duration)}</p>
        <p className="text-[11px] text-slate-500">
          {video.resolution ? `${video.resolution.width}×${video.resolution.height}` : '–'}
          {video.fps ? ` · ${video.fps.toFixed(1)} fps` : ''} · {video.codec || 'unknown'}
        </p>
      </td>
      <td className="px-4 py-3">
        <span className={`inline-flex items-center space-x-2 px-2.5 py-1 rounded-full text-[11px] font-bold border ${meta.className}`}>
          {isActive && <Loader2 className="w-3 h-3 animate-spin" />}
          <span>{meta.label}</span>
        </span>
        {isActive && (
          <div className="mt-2 w-28 h-1.5 rounded-full bg-slate-800 overflow-hidden">
            <div
              className="h-full bg-gradient-to-r from-cyan-400 to-indigo-500 transition-all"
              style={{ width: `${video.processing_progress}%` }}
            />
          </div>
        )}
        {video.processing_status === 'failed' && video.error_message && (
          <p className="mt-1 text-[11px] text-rose-400 max-w-[200px] truncate">{video.error_message}</p>
        )}
      </td>
      <td className="px-4 py-3 text-slate-300">
        <p>{video.person_count} persons · {video.face_count} faces</p>
        <p className="text-[11px] text-slate-500">{video.frame_count} frames · {video.embedding_count} embeddings</p>
      </td>
      <td className="px-4 py-3">
        <div className="flex items-center justify-end space-x-1" onClick={(e) => e.stopPropagation()}>
          {video.processing_status === 'completed' && (
            <IconBtn title="Process" onClick={() => onControl('process')} disabled={busy}><Play className="w-4 h-4" /></IconBtn>
          )}
          {ACTIVE.includes(video.processing_status) && (
            <>
              {video.processing_status === 'paused' ? (
                <IconBtn title="Resume" onClick={() => onControl('resume')} disabled={busy}><Play className="w-4 h-4" /></IconBtn>
              ) : (
                <IconBtn title="Pause" onClick={() => onControl('pause')} disabled={busy}><Pause className="w-4 h-4" /></IconBtn>
              )}
              <IconBtn title="Cancel" onClick={() => onControl('cancel')} disabled={busy}><X className="w-4 h-4" /></IconBtn>
            </>
          )}
          <IconBtn title="Search faces" onClick={() => onOpen()}><Search className="w-4 h-4" /></IconBtn>
          <IconBtn title="Delete" danger onClick={onDelete} disabled={busy}><Trash2 className="w-4 h-4" /></IconBtn>
        </div>
      </td>
    </tr>
  );
};

const IconBtn: React.FC<{
  title: string;
  onClick: () => void;
  danger?: boolean;
  disabled?: boolean;
  children: React.ReactNode;
}> = ({ title, onClick, danger, disabled, children }) => (
  <button
    title={title}
    onClick={onClick}
    disabled={disabled}
    className={`p-2 rounded-lg border transition disabled:opacity-40 ${
      danger
        ? 'text-rose-400 border-rose-500/20 hover:bg-rose-500/10'
        : 'text-slate-400 border-slate-700 hover:text-cyan-300 hover:border-cyan-500/40'
    }`}
  >
    {children}
  </button>
);