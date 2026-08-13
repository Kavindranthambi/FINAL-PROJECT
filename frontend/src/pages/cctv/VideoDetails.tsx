import React, { useMemo, useState } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  ArrowLeft,
  FileSearch,
  Play,
  Pause,
  X,
  ImageOff,
  ScanFace,
  Users,
  Clapperboard,
  Loader2,
  Sparkles,
} from 'lucide-react';
import {
  cctvService,
  STATUS_META,
  formatBytes,
  formatDuration,
  VideoRecord,
  FaceItem,
  TrackItem,
  FaceSearchHit,
} from '../../services/cctvService';

export const VideoDetails: React.FC = () => {
  const { id } = useParams<{ id: string }>();
  const videoId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [tab, setTab] = useState<'frames' | 'tracks' | 'faces' | 'search'>('frames');

  const { data: video, isLoading } = useQuery({
    queryKey: ['cctv-video', videoId],
    queryFn: () => cctvService.getVideo(videoId),
    enabled: !Number.isNaN(videoId),
  });

  const controlMutation = useMutation({
    mutationFn: (action: 'process' | 'pause' | 'resume' | 'cancel') => {
      const map = {
        process: cctvService.startProcessing,
        pause: cctvService.pause,
        resume: cctvService.resume,
        cancel: cctvService.cancel,
      };
      return map[action](videoId);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['cctv-video', videoId] });
      queryClient.invalidateQueries({ queryKey: ['cctv-videos'] });
    },
  });

  if (isLoading) {
    return <div className="p-10 text-center text-slate-400">Loading recording…</div>;
  }
  if (!video) {
    return <div className="p-10 text-center text-slate-400">Recording not found.</div>;
  }

  const meta = STATUS_META[video.processing_status] ?? STATUS_META.uploaded;
  const isActive = ['queued', 'processing', 'paused'].includes(video.processing_status);

  return (
    <div className="p-6 space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between gap-4">
        <div className="flex items-start space-x-3 min-w-0">
          <button
            onClick={() => navigate('/cctv-history')}
            className="p-2 rounded-xl border border-slate-700 text-slate-400 hover:text-cyan-300 hover:border-cyan-500/40 mt-0.5"
          >
            <ArrowLeft className="w-4 h-4" />
          </button>
          <div className="min-w-0">
            <h1 className="text-xl font-extrabold text-white tracking-tight truncate">
              {video.original_name || video.filename}
            </h1>
            <div className="flex flex-wrap items-center gap-2 mt-2 text-xs text-slate-400">
              <span className={`px-2.5 py-1 rounded-full font-bold border ${meta.className}`}>
                {isActive && <Loader2 className="w-3 h-3 animate-spin inline mr-1" />}
                {meta.label}
              </span>
              <span className="px-2.5 py-1 rounded-full bg-slate-800/70 border border-slate-700">{video.camera_id || 'no camera id'}</span>
              <span className="px-2.5 py-1 rounded-full bg-slate-800/70 border border-slate-700">{formatDuration(video.duration)}</span>
              <span className="px-2.5 py-1 rounded-full bg-slate-800/70 border border-slate-700">
                {video.resolution ? `${video.resolution.width}×${video.resolution.height}` : '–'} @ {video.fps?.toFixed(1) ?? '–'} fps
              </span>
              <span className="px-2.5 py-1 rounded-full bg-slate-800/70 border border-slate-700">{video.codec || 'unknown'} codec</span>
              <span className="px-2.5 py-1 rounded-full bg-slate-800/70 border border-slate-700">{formatBytes(video.file_size)}</span>
            </div>
            {isActive && (
              <div className="mt-3 w-64 h-2 rounded-full bg-slate-800 overflow-hidden">
                <div className="h-full bg-gradient-to-r from-cyan-400 to-indigo-500 transition-all" style={{ width: `${video.processing_progress}%` }} />
              </div>
            )}
            {video.processing_status === 'failed' && video.error_message && (
              <p className="mt-2 text-xs text-rose-400">{video.error_message}</p>
            )}
          </div>
        </div>

        <div className="flex items-center space-x-1 shrink-0">
          {video.processing_status === 'completed' && (
            <Btn onClick={() => controlMutation.mutate('process')}><Play className="w-4 h-4" /> Re-process</Btn>
          )}
          {isActive && (
            video.processing_status === 'paused' ? (
              <Btn onClick={() => controlMutation.mutate('resume')}><Play className="w-4 h-4" /> Resume</Btn>
            ) : (
              <Btn onClick={() => controlMutation.mutate('pause')}><Pause className="w-4 h-4" /> Pause</Btn>
            )
          )}
          {isActive && (
            <Btn danger onClick={() => controlMutation.mutate('cancel')}><X className="w-4 h-4" /> Cancel</Btn>
          )}
        </div>
      </div>

      {/* Stats */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <Stat label="Frames selected" value={video.frame_count} />
        <Stat label="Persons tracked" value={video.person_count} />
        <Stat label="Faces extracted" value={video.face_count} />
        <Stat label="Embeddings" value={video.embedding_count} />
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-2">
        {([
          ['frames', 'Sampled Frames', Clapperboard],
          ['tracks', 'Tracked Persons', Users],
          ['faces', 'Face Gallery', ScanFace],
          ['search', 'Similarity Search', FileSearch],
        ] as const).map(([key, label, Icon]) => (
          <button
            key={key}
            onClick={() => setTab(key)}
            className={`flex items-center space-x-2 px-4 py-2 rounded-xl text-sm font-semibold border transition ${
              tab === key
                ? 'bg-cyan-500/15 text-cyan-300 border-cyan-500/40'
                : 'bg-slate-900/60 text-slate-400 border-slate-800 hover:text-slate-200'
            }`}
          >
            <Icon className="w-4 h-4" />
            <span>{label}</span>
          </button>
        ))}
      </div>

      {video.processing_status !== 'completed' && tab !== 'search' && (
        <div className="p-6 rounded-2xl border border-dashed border-slate-700 text-center text-sm text-slate-400">
          Analysis results become available once processing completes.
          {video.processing_status === 'failed' && ' The last run failed — fix the file or re-process.'}
        </div>
      )}

      {tab === 'frames' && <FramesPanel videoId={videoId} />}
      {tab === 'tracks' && <TracksPanel videoId={videoId} />}
      {tab === 'faces' && <FacesPanel videoId={videoId} />}
      {tab === 'search' && <SearchPanel videoId={videoId} />}
    </div>
  );
};

/* ---------------------------------------------------------------- */

const FramesPanel: React.FC<{ videoId: number }> = ({ videoId }) => {
  const videoRef = React.useRef<HTMLVideoElement>(null);
  const [playerUrl, setPlayerUrl] = useState<string | null>(null);
  const { data } = useQuery({
    queryKey: ['cctv-frames', videoId],
    queryFn: () => cctvService.getFrames(videoId, 1, 100),
  });

  React.useEffect(() => {
    let objectUrl: string | null = null;
    cctvService
      .getVideoBlobUrl(videoId)
      .then((url) => {
        objectUrl = url;
        setPlayerUrl(url);
      })
      .catch(() => setPlayerUrl(null));
    return () => {
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [videoId]);

  const seekTo = (seconds: number) => {
    const el = videoRef.current;
    if (el) {
      el.currentTime = Math.max(0, seconds);
      el.play().catch(() => undefined);
    }
  };

  return (
    <div className="space-y-3">
      {playerUrl && (
        <div className="rounded-2xl overflow-hidden border border-slate-800 bg-slate-950">
          <video ref={videoRef} src={playerUrl} controls preload="metadata" className="w-full max-h-[420px] bg-black">
            Your browser does not support video playback.
          </video>
          <p className="px-3 py-2 text-[11px] text-slate-500 bg-slate-900/80">
            Click any sampled frame below to jump the timeline to that moment.
          </p>
        </div>
      )}
      <p className="text-xs text-slate-500 uppercase tracking-widest font-semibold">
        {data?.total ?? 0} sampled frames · scene-change frames highlighted
      </p>
      {(!data?.items || data.items.length === 0) && (
        <div className="flex items-center justify-center p-10 rounded-2xl border border-slate-800 bg-slate-900/40 text-slate-500 text-sm">
          <ImageOff className="w-5 h-5 mr-2" /> No sampled frames.
        </div>
      )}
      <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-6 gap-3">
        {data?.items.map((f) => (
          <button
            key={f.id}
            onClick={() => seekTo(f.timestamp)}
            className="rounded-xl overflow-hidden border border-slate-800 bg-slate-900/60 text-left hover:border-cyan-500/50 focus:outline-none focus:ring-2 focus:ring-cyan-500/50 transition"
          >
            {f.image_url ? (
              <img src={f.image_url} alt={`frame ${f.frame_number}`} className="w-full aspect-video object-cover" loading="lazy" />
            ) : (
              <div className="w-full aspect-video flex items-center justify-center bg-slate-950 text-slate-600">
                <ImageOff className="w-5 h-5" />
              </div>
            )}
            <div className="px-2 py-1.5 flex items-center justify-between">
              <span className="text-[11px] font-semibold text-slate-300">#{f.frame_number}</span>
              <span className="flex items-center space-x-1">
                {f.scene_change && (
                  <span className="text-[10px] font-bold px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-400 border border-amber-500/30">CUT</span>
                )}
                <span className="text-[10px] text-slate-500">{f.timestamp.toFixed(1)}s</span>
              </span>
            </div>
          </button>
        ))}
      </div>
    </div>
  );
};

const TracksPanel: React.FC<{ videoId: number }> = ({ videoId }) => {
  const { data } = useQuery({
    queryKey: ['cctv-tracks', videoId],
    queryFn: () => cctvService.getTracks(videoId),
  });
  const tracks = data?.items ?? [];
  return (
    <div className="grid md:grid-cols-2 gap-3">
      {tracks.length === 0 && (
        <div className="md:col-span-2 flex items-center justify-center p-10 rounded-2xl border border-slate-800 bg-slate-900/40 text-slate-500 text-sm">
          <Users className="w-5 h-5 mr-2" /> No persons tracked.
        </div>
      )}
      {tracks.map((t) => (
        <TrackCard key={t.id} track={t} />
      ))}
    </div>
  );
};

const TrackCard: React.FC<{ track: TrackItem }> = ({ track }) => {
  const movement = track.movement ?? [];
  const width = 280;
  const height = 120;
  const maxX = Math.max(...movement.map((p) => p.x), 1);
  const maxY = Math.max(...movement.map((p) => p.y), 1);
  return (
    <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 space-y-3">
      <div className="flex items-center justify-between">
        <div className="flex items-center space-x-2">
          <span className="w-8 h-8 rounded-lg bg-cyan-500/15 border border-cyan-500/30 flex items-center justify-center text-cyan-300 font-bold text-sm">
            {track.track_id}
          </span>
          <div>
            <p className="text-sm font-bold text-slate-200">Person #{track.track_id}</p>
            <p className="text-[11px] text-slate-500">
              seen {track.frames_count}× · {track.entry_timestamp.toFixed(1)}s → {track.exit_timestamp?.toFixed(1) ?? '–'}s
            </p>
          </div>
        </div>
      </div>
      <svg viewBox={`0 0 ${width} ${height}`} className="w-full rounded-xl bg-slate-950 border border-slate-800">
        <polyline
          fill="none"
          stroke="url(#grad)"
          strokeWidth="2"
          strokeLinecap="round"
          strokeLinejoin="round"
          points={movement
            .map((p) => `${((p.x / maxX) * (width - 12) + 6).toFixed(1)},${((p.y / maxY) * (height - 12) + 6).toFixed(1)}`)
            .join(' ')}
        />
        <defs>
          <linearGradient id="grad" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#22d3ee" />
            <stop offset="100%" stopColor="#6366f1" />
          </linearGradient>
        </defs>
      </svg>
    </div>
  );
};

const FacesPanel: React.FC<{ videoId: number }> = ({ videoId }) => {
  const { data } = useQuery({
    queryKey: ['cctv-faces', videoId],
    queryFn: () => cctvService.getFaces(videoId),
  });
  const faces = data?.items ?? [];
  return (
    <div className="space-y-3">
      <p className="text-xs text-slate-500 uppercase tracking-widest font-semibold">
        {faces.length} best-quality face snapshots · quality score 0–100
      </p>
      {faces.length === 0 && (
        <div className="flex items-center justify-center p-10 rounded-2xl border border-slate-800 bg-slate-900/40 text-slate-500 text-sm">
          <ScanFace className="w-5 h-5 mr-2" /> No faces extracted.
        </div>
      )}
      <div className="grid grid-cols-2 md:grid-cols-4 xl:grid-cols-6 gap-3">
        {faces.map((f) => (
          <div key={f.id} className="rounded-xl overflow-hidden border border-slate-800 bg-slate-900/60 group">
            {f.image_url ? (
              <img src={f.image_url} alt={`face ${f.id}`} className="w-full aspect-square object-cover group-hover:scale-105 transition-transform" loading="lazy" />
            ) : (
              <div className="w-full aspect-square flex items-center justify-center bg-slate-950 text-slate-600"><ImageOff className="w-5 h-5" /></div>
            )}
            <div className="px-2 py-1.5 flex items-center justify-between">
              <span className="text-[11px] font-semibold text-slate-300">#{f.id} · track {f.track_id}</span>
              <span className={`text-[10px] font-bold px-1.5 py-0.5 rounded ${
                f.quality_score >= 70 ? 'bg-emerald-500/15 text-emerald-400'
                : f.quality_score >= 40 ? 'bg-amber-500/15 text-amber-400'
                : 'bg-rose-500/15 text-rose-400'
              }`}>
                {f.quality_score.toFixed(0)}
              </span>
            </div>
            <p className="px-2 pb-1.5 text-[10px] text-slate-500">{f.timestamp.toFixed(1)}s · frame {f.frame_number}</p>
          </div>
        ))}
      </div>
    </div>
  );
};

const SearchPanel: React.FC<{ videoId: number }> = ({ videoId }) => {
  const [file, setFile] = useState<File | null>(null);
  const [topK, setTopK] = useState(10);
  const [threshold, setThreshold] = useState<string>('0.45');
  const [hits, setHits] = useState<FaceSearchHit[]>([]);
  const [queryType, setQueryType] = useState<string>('');
  const mutation = useMutation({
    mutationFn: () =>
      cctvService.searchSimilar({
        file: file ?? undefined,
        top_k: topK,
        threshold: threshold ? Number(threshold) : undefined,
        video_id: videoId,
      }),
    onSuccess: (res) => {
      setHits(res.hits);
      setQueryType(res.query_type);
    },
  });
  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <p className="text-sm text-slate-300 flex items-center space-x-2">
          <Sparkles className="w-4 h-4 text-cyan-400" />
          <span>
            Upload a suspect photo to find the closest matching faces seen in this recording
            (ArcFace cosine similarity over extracted snapshots).
          </span>
        </p>
        <div className="flex flex-col md:flex-row md:items-center gap-3">
          <label className="flex-1 flex items-center justify-center space-x-2 px-4 py-2.5 rounded-xl text-sm font-semibold text-cyan-400 bg-cyan-500/10 border border-cyan-500/30 hover:bg-cyan-500/20 cursor-pointer transition">
            <ScanFace className="w-4 h-4" />
            <span>{file ? file.name : 'Choose suspect photo'}</span>
            <input
              type="file"
              accept="image/*"
              className="hidden"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
            />
          </label>
          <input
            value={topK}
            onChange={(e) => setTopK(Number(e.target.value))}
            type="number" min={1} max={100}
            className="w-24 px-3 py-2 rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-200 text-center"
            title="Top K results"
          />
          <input
            value={threshold}
            onChange={(e) => setThreshold(e.target.value)}
            type="number" min={0} max={1} step={0.05}
            className="w-24 px-3 py-2 rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-200 text-center"
            title="Similarity threshold"
          />
          <button
            onClick={() => mutation.mutate()}
            disabled={!file || mutation.isPending}
            className="flex items-center justify-center space-x-2 px-5 py-2.5 rounded-xl text-sm font-bold text-white bg-gradient-to-r from-cyan-500 to-indigo-500 hover:opacity-90 disabled:opacity-40 transition"
          >
            {mutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileSearch className="w-4 h-4" />}
            <span>Find matches</span>
          </button>
        </div>
        {mutation.isError && <p className="text-xs text-rose-400">Search failed: {(mutation.error as Error).message}</p>}
      </div>

      {hits.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {hits.map((h) => (
            <div key={h.face_id} className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 flex space-x-4">
              <div className="shrink-0">
                {h.image_url ? (
                  <img src={h.image_url} className="w-16 h-16 rounded-xl object-cover" alt="" />
                ) : (
                  <div className="w-16 h-16 rounded-xl bg-slate-950 border border-slate-800 flex items-center justify-center text-slate-600">
                    <ScanFace className="w-6 h-6" />
                  </div>
                )}
              </div>
              <div className="min-w-0">
                <p className="text-sm font-bold text-slate-200">
                  {h.score != null ? (h.score * 100).toFixed(1) : '–'}% match
                </p>
                <p className="text-[11px] text-slate-400 mt-0.5">face #{h.face_id} · track #{h.track_id}</p>
                <p className="text-[11px] text-slate-500">
                  {h.timestamp != null ? `${h.timestamp.toFixed(1)}s` : '–'} · frame {h.frame_number ?? '–'}
                  {h.quality_score != null ? ` · quality ${h.quality_score.toFixed(0)}` : ''}
                </p>
              </div>
            </div>
          ))}
        </div>
      )}
      {hits.length === 0 && !mutation.isPending && mutation.isSuccess && (
        <p className="text-sm text-slate-400 text-center">No faces matched above the selected threshold.</p>
      )}
    </div>
  );
};

/* ---------------------------------------------------------------- */

const Stat: React.FC<{ label: string; value: number }> = ({ label, value }) => (
  <div className="p-4 rounded-2xl bg-slate-900/70 border border-slate-800">
    <p className="text-[11px] uppercase tracking-widest text-slate-500 font-semibold">{label}</p>
    <p className="mt-1 text-2xl font-extrabold text-white">{value}</p>
  </div>
);

const Btn: React.FC<{ children: React.ReactNode; onClick: () => void; danger?: boolean }> = ({
  children, onClick, danger,
}) => (
  <button
    onClick={onClick}
    className={`flex items-center space-x-1.5 px-3 py-2 rounded-xl text-xs font-semibold border transition ${
      danger
        ? 'text-rose-400 bg-rose-500/10 border-rose-500/25 hover:bg-rose-500/20'
        : 'text-cyan-400 bg-cyan-500/10 border-cyan-500/30 hover:bg-cyan-500/20'
    }`}
  >
    {children}
  </button>
);