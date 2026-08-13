import React, { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { FileSearch, Loader2, ScanFace, Sparkles, Video, Camera } from 'lucide-react';
import { cctvService, FaceSearchHit } from '../../services/cctvService';

export const FaceSearchPage: React.FC = () => {
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [embeddingText, setEmbeddingText] = useState('');
  const [topK, setTopK] = useState(20);
  const [threshold, setThreshold] = useState('0.35');
  const [videoId, setVideoId] = useState<string>('');
  const [cameraId, setCameraId] = useState('');
  const [minQuality, setMinQuality] = useState('');
  const [hits, setHits] = useState<FaceSearchHit[]>([]);
  const [searched, setSearched] = useState(false);

  const { data: videos } = useQuery({
    queryKey: ['cctv-videos-all'],
    queryFn: () => cctvService.listVideos({ page: 1, size: 100 }),
  });

  const mutation = useMutation({
    mutationFn: async () => {
      const hasVector = !!(file || embeddingText.trim());
      if (hasVector) {
        const res = await cctvService.searchSimilar({
          file: file ?? undefined,
          embedding: embeddingText.trim() ? parseEmbedding(embeddingText) : undefined,
          top_k: topK,
          threshold: threshold ? Number(threshold) : undefined,
          video_id: videoId ? Number(videoId) : undefined,
          camera_id: cameraId || undefined,
        });
        return { hits: res.hits as FaceSearchHit[], mode: 'similarity' as const };
      }
      const res = await cctvService.searchFaces({
        video_id: videoId ? Number(videoId) : undefined,
        camera_id: cameraId || undefined,
        min_quality: minQuality ? Number(minQuality) : undefined,
        page: 1,
        size: topK,
      });
      return { hits: res.items, mode: 'metadata' as const };
    },
    onSuccess: (res) => {
      setHits(res.hits);
      setSearched(true);
    },
  });

  return (
    <div className="p-6 space-y-6">
      <div>
        <h1 className="text-2xl font-extrabold text-white tracking-tight">Historical Face Search</h1>
        <p className="text-sm text-slate-400 mt-1">
          Search every processed recording by a suspect photo or an ArcFace embedding vector.
        </p>
      </div>

      {/* Search form */}
      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
        <p className="text-sm text-slate-300 flex items-center space-x-2">
          <Sparkles className="w-4 h-4 text-cyan-400" />
          <span>Upload a suspect photo (or paste a 512-d embedding) to find matching faces across all cameras.</span>
        </p>

        <div className="grid md:grid-cols-2 gap-3">
          <label className="flex items-center justify-center space-x-2 px-4 py-2.5 rounded-xl text-sm font-semibold text-cyan-400 bg-cyan-500/10 border border-cyan-500/30 hover:bg-cyan-500/20 cursor-pointer transition">
            <ScanFace className="w-4 h-4" />
            <span className="truncate">{file ? file.name : 'Choose suspect photo'}</span>
            <input
              type="file"
              accept="image/*"
              className="hidden"
              onChange={(e) => {
                setFile(e.target.files?.[0] ?? null);
                setEmbeddingText('');
              }}
            />
          </label>
          <input
            value={embeddingText}
            onChange={(e) => {
              setEmbeddingText(e.target.value);
              if (e.target.value.trim()) setFile(null);
            }}
            placeholder="…or paste an embedding JSON array (512 floats)"
            className="px-3 py-2.5 rounded-xl bg-slate-950 border border-slate-700 text-sm text-slate-200 placeholder-slate-600 outline-none focus:border-cyan-500/60"
          />
        </div>

        <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
          <div>
            <label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold">Video</label>
            <select
              value={videoId}
              onChange={(e) => setVideoId(e.target.value)}
              className="w-full mt-1 px-2 py-2 rounded-lg bg-slate-950 border border-slate-700 text-xs text-slate-200 outline-none"
            >
              <option value="">All videos</option>
              {videos?.items.map((v) => (
                <option key={v.id} value={v.id}>
                  #{v.id} · {(v.original_name || v.filename).slice(0, 28)}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold">Top K</label>
            <input
              value={topK}
              onChange={(e) => setTopK(Number(e.target.value))}
              type="number" min={1} max={200}
              className="w-full mt-1 px-2 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-slate-200 outline-none"
            />
          </div>
          <div>
            <label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold">Threshold</label>
            <input
              value={threshold}
              onChange={(e) => setThreshold(e.target.value)}
              type="number" min={0} max={1} step={0.05}
              className="w-full mt-1 px-2 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-slate-200 outline-none"
            />
          </div>
          <div>
            <label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold">Camera ID</label>
            <input
              value={cameraId}
              onChange={(e) => setCameraId(e.target.value)}
              placeholder="CAM-01"
              className="w-full mt-1 px-2 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-slate-200 placeholder-slate-600 outline-none"
            />
          </div>
          <div>
            <label className="text-[10px] uppercase tracking-widest text-slate-500 font-semibold">Min quality</label>
            <input
              value={minQuality}
              onChange={(e) => setMinQuality(e.target.value)}
              type="number" min={0} max={100}
              className="w-full mt-1 px-2 py-2 rounded-lg bg-slate-950 border border-slate-700 text-sm text-slate-200 outline-none"
            />
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={() => mutation.mutate()}
            disabled={mutation.isPending}
            className="flex items-center justify-center space-x-2 px-5 py-2.5 rounded-xl text-sm font-bold text-white bg-gradient-to-r from-cyan-500 to-indigo-500 hover:opacity-90 disabled:opacity-40 transition"
          >
            {mutation.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <FileSearch className="w-4 h-4" />}
            <span>Search faces</span>
          </button>
          <button
            onClick={() => {
              setHits([]);
              setSearched(false);
              setFile(null);
              setEmbeddingText('');
              setVideoId('');
              setCameraId('');
              setMinQuality('');
            }}
            className="px-3 py-2.5 rounded-xl text-xs font-semibold text-slate-400 border border-slate-700 hover:text-slate-200 transition"
          >
            Reset
          </button>
        </div>
        {mutation.isError && <p className="text-xs text-rose-400">Search failed: {(mutation.error as Error).message}</p>}
      </div>

      {/* Results */}
      {hits.length > 0 && <FaceGridHits hits={hits} onOpen={navigate} />}

      {searched && hits.length === 0 && !mutation.isPending && (
        <p className="text-sm text-slate-400 text-center">No faces matched the selected criteria.</p>
      )}
    </div>
  );
};

const FaceGridHits: React.FC<{ hits: FaceSearchHit[]; onOpen: (path: string) => void }> = ({
  hits,
  onOpen,
}) => {
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
      {hits.map((h) => (
        <div key={h.face_id} className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4 flex space-x-4 hover:border-cyan-500/40 transition">
          <div className="shrink-0">
            {h.image_url ? (
              <img src={h.image_url} className="w-16 h-16 rounded-xl object-cover" alt="" />
            ) : (
              <div className="w-16 h-16 rounded-xl bg-slate-950 border border-slate-800 flex items-center justify-center text-slate-600">
                <ScanFace className="w-6 h-6" />
              </div>
            )}
          </div>
          <div className="min-w-0 flex-1">
            <p className="text-sm font-bold text-slate-200">{h.score != null ? (h.score * 100).toFixed(1) : '–'}% match</p>
            <p className="text-[11px] text-slate-400 mt-0.5 flex items-center space-x-1">
              <Video className="w-3 h-3" />
              <span className="truncate">#{h.video_id} · track #{h.track_id}</span>
            </p>
            <p className="text-[11px] text-slate-500">
              {h.timestamp != null ? `${h.timestamp.toFixed(1)}s` : '–'} · frame {h.frame_number ?? '–'}
              {h.quality_score != null ? ` · quality ${h.quality_score.toFixed(0)}` : ''}
            </p>
            {h.camera_id && (
              <p className="text-[10px] text-slate-500 flex items-center space-x-1">
                <Camera className="w-3 h-3" /> {h.camera_id}
              </p>
            )}
          </div>
          <button
            onClick={() => onOpen(`/cctv-history/videos/${h.video_id}`)}
            className="shrink-0 self-center px-2.5 py-1.5 rounded-lg text-[10px] font-bold text-cyan-400 bg-cyan-500/10 border border-cyan-500/30 hover:bg-cyan-500/20 transition"
          >
            Open
          </button>
        </div>
      ))}
    </div>
  );
};

function parseEmbedding(text: string): number[] {
  try {
    const parsed = JSON.parse(text);
    if (Array.isArray(parsed)) return parsed.map(Number).filter(Number.isFinite);
  } catch {
    return text
      .split(/[,\s]+/)
      .map(Number)
      .filter(Number.isFinite);
  }
  return [];
}