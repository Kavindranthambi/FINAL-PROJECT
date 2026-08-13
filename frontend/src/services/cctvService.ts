import { api } from './api';
import { useAuthStore } from '../store/useAuthStore';

export interface VideoRecord {
  id: number;
  camera_id?: string | null;
  filename: string;
  original_name?: string | null;
  file_size: number;
  sha256?: string | null;
  duration?: number | null;
  fps?: number | null;
  resolution?: { width: number; height: number } | null;
  codec?: string | null;
  processing_status: string;
  processing_progress: number;
  error_message?: string | null;
  frame_count: number;
  person_count: number;
  face_count: number;
  embedding_count: number;
  created_at?: string | null;
  processed_at?: string | null;
}

export interface VideoListResponse {
  page: number;
  size: number;
  total: number;
  items: VideoRecord[];
}

export interface VideoStatus {
  video_id: number;
  processing_status: string;
  processing_progress: number;
  error_message?: string | null;
  live?: {
    running?: boolean;
    stage?: string;
    progress?: number;
    paused?: boolean;
    cancel_requested?: boolean;
  };
}

export interface FrameItem {
  id: number;
  video_id: number;
  frame_number: number;
  timestamp: number;
  scene_change: boolean;
  motion_score: number;
  image_url?: string | null;
}

export interface TrackItem {
  id: number;
  video_id: number;
  track_id: number;
  entry_timestamp: number;
  exit_timestamp?: number | null;
  duration?: number | null;
  first_seen: number;
  last_seen: number;
  frames_count: number;
  best_face_id?: number | null;
  movement?: Array<{ frame: number; t: number; x: number; y: number }>;
}

export interface FaceItem {
  id: number;
  track_id: number;
  frame_number: number;
  timestamp: number;
  quality_score: number;
  confidence: number;
  image_url?: string | null;
  image_path: string;
  is_best: boolean;
}

export interface FaceSearchHit {
  face_id: number;
  track_id?: number | null;
  track_pk_id?: number | null;
  video_id?: number | null;
  video_filename?: string | null;
  camera_id?: string | null;
  timestamp?: number | null;
  frame_number?: number | null;
  quality_score?: number | null;
  image_url?: string | null;
  image_path?: string | null;
  score?: number | null;
}

export interface CctvAnalytics {
  total_videos: number;
  processed_videos: number;
  total_persons: number;
  total_faces: number;
  total_embeddings: number;
  total_frames: number;
  average_processing_seconds: number;
  storage_bytes: number;
}

export const formatBytes = (bytes: number): string => {
  if (!bytes) return '0 B';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  const i = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  return `${(bytes / Math.pow(1024, i)).toFixed(1)} ${units[i]}`;
};

export const formatDuration = (seconds?: number | null): string => {
  if (!seconds) return '–';
  const m = Math.floor(seconds / 60);
  const s = Math.round(seconds % 60);
  return m > 0 ? `${m}m ${s}s` : `${s}s`;
};

export const STATUS_META: Record<string, { label: string; className: string }> = {
  uploaded: { label: 'Uploaded', className: 'bg-slate-700/40 text-slate-300 border-slate-600/40' },
  queued: { label: 'Queued', className: 'bg-amber-500/10 text-amber-400 border-amber-500/30' },
  processing: { label: 'Processing', className: 'bg-cyan-500/10 text-cyan-400 border-cyan-500/30' },
  paused: { label: 'Paused', className: 'bg-orange-500/10 text-orange-400 border-orange-500/30' },
  completed: { label: 'Completed', className: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/30' },
  failed: { label: 'Failed', className: 'bg-rose-500/10 text-rose-400 border-rose-500/30' },
  cancelled: { label: 'Cancelled', className: 'bg-slate-600/30 text-slate-400 border-slate-500/40' },
};

export const cctvService = {
  uploadVideo: async (file: File, cameraId?: string, autoStart = true) => {
    const formData = new FormData();
    formData.append('file', file);
    if (cameraId) formData.append('camera_id', cameraId);
    formData.append('auto_start', String(autoStart));
    const response = await api.post('/cctv/videos', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return response.data as { video_id: number; message: string };
  },

  /**
   * Resumable chunked upload for large recordings.
   *
   * Returns a controller object: ``{ promise, cancel }``.
   * ``onProgress(bytesSent, totalBytes)`` fires per chunk so the UI can
   * render a live progress bar; ``cancel()`` aborts the in-flight request
   * and asks the server to drop its partial file.
   */
  uploadChunked(
    file: File,
    cameraId?: string,
    autoStart = true,
    chunkSize = 8 * 1024 * 1024,
    onProgress?: (sent: number, total: number) => void,
  ): { promise: Promise<{ video_id: number; message: string }>; cancel: () => void } {
    const controller = new AbortController();
    const token = useAuthStore.getState().accessToken;
    const base = api.defaults.baseURL || '/api/v1';
    const headers = (multipart = false) => ({
      Authorization: `Bearer ${token}`,
      ...(multipart ? {} : { 'Content-Type': 'application/x-www-form-urlencoded' }),
    });

    const post = async (url: string, body: BodyInit, multipart = false) => {
      const res = await fetch(`${base}${url}`, {
        method: 'POST',
        headers: headers(multipart),
        body,
        signal: controller.signal,
      });
      const payload = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(
          (payload as { detail?: string; message?: string }).detail ||
            (payload as { message?: string }).message ||
            `HTTP ${res.status}`,
        );
      }
      return payload as Record<string, unknown>;
    };

    let uploadId = '';

    const promise = (async () => {
      onProgress?.(0, file.size);
      const plan = (await post(
        '/cctv/upload/init',
        new URLSearchParams({
          filename: file.name,
          total_size: String(file.size),
          ...(cameraId ? { camera_id: cameraId } : {}),
          auto_start: String(autoStart),
        }),
      )) as { upload_id: string; chunk_size: number; chunk_count: number };
      uploadId = plan.upload_id;

      let sent = 0;
      for (let i = 0; i < plan.chunk_count; i++) {
        const start = i * plan.chunk_size;
        const blob = file.slice(start, Math.min(start + plan.chunk_size, file.size));
        const form = new FormData();
        form.append('index', String(i));
        form.append('chunk', blob, `chunk-${i}`);
        await post(`/cctv/upload/${uploadId}/chunk`, form, true);
        sent += blob.size;
        onProgress?.(sent, file.size);
      }

      const completed = (await post(
        `/cctv/upload/${uploadId}/complete`,
        new URLSearchParams({
          ...(cameraId ? { camera_id: cameraId } : {}),
          auto_start: String(autoStart),
        }),
      )) as { video_id: number; message: string };
      onProgress?.(file.size, file.size);
      return completed;
    })();

    return {
      promise,
      cancel: async () => {
        controller.abort();
        if (uploadId) {
          try {
            await fetch(`${base}/cctv/upload/${uploadId}/cancel`, {
              method: 'POST',
              headers: headers(),
            });
          } catch {
            /* best-effort cleanup */
          }
        }
      },
    };
  },

  uploadBatch: async (files: File[], cameraId?: string, autoStart = true) => {
    const formData = new FormData();
    for (const f of files) formData.append('files', f);
    if (cameraId) formData.append('camera_id', cameraId);
    formData.append('auto_start', String(autoStart));
    const response = await api.post('/cctv/videos/batch', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 0,
    });
    return response.data as {
      total: number;
      succeeded: number;
      failed: number;
      items: Array<{ filename: string; success: boolean; video_id?: number; error?: string }>;
    };
  },

  getVideoBlobUrl: async (id: number): Promise<string> => {
    const response = await api.get(`/cctv/videos/${id}/file`, { responseType: 'blob' });
    return URL.createObjectURL(response.data as Blob);
  },

  listVideos: async (params?: { page?: number; size?: number; status?: string; camera_id?: string }): Promise<VideoListResponse> => {
    const response = await api.get<VideoListResponse>('/cctv/videos', { params });
    return response.data;
  },

  getVideo: async (id: number): Promise<VideoRecord> => {
    const response = await api.get<VideoRecord>(`/cctv/videos/${id}`);
    return response.data;
  },

  deleteVideo: async (id: number): Promise<{ video_id: number; message: string }> => {
    const response = await api.delete(`/cctv/videos/${id}`);
    return response.data;
  },

  startProcessing: async (id: number) => {
    const response = await api.post(`/cctv/videos/${id}/process`);
    return response.data;
  },

  getStatus: async (id: number): Promise<VideoStatus> => {
    const response = await api.get<VideoStatus>(`/cctv/videos/${id}/status`);
    return response.data;
  },

  pause: async (id: number) => {
    const response = await api.post(`/cctv/videos/${id}/pause`);
    return response.data;
  },

  resume: async (id: number) => {
    const response = await api.post(`/cctv/videos/${id}/resume`);
    return response.data;
  },

  cancel: async (id: number) => {
    const response = await api.post(`/cctv/videos/${id}/cancel`);
    return response.data;
  },

  getFrames: async (id: number, page = 1, size = 50) => {
    const response = await api.get(`/cctv/videos/${id}/frames`, { params: { page, size } });
    return response.data as { video_id: number; page: number; size: number; total: number; items: FrameItem[] };
  },

  getTracks: async (id: number) => {
    const response = await api.get(`/cctv/videos/${id}/tracks`);
    return response.data as { video_id: number; total: number; items: TrackItem[] };
  },

  getFaces: async (id: number, trackId?: number) => {
    const response = await api.get(`/cctv/videos/${id}/faces`, { params: { track_id: trackId } });
    return response.data as { video_id: number; total: number; items: FaceItem[] };
  },

  searchFaces: async (params: {
    video_id?: number; camera_id?: string; track_id?: number;
    timestamp_from?: number; timestamp_to?: number;
    date_from?: string; date_to?: string; min_quality?: number;
    page?: number; size?: number;
  }): Promise<{ page: number; size: number; total: number; items: FaceSearchHit[] }> => {
    const response = await api.get('/cctv/search/faces', { params });
    return response.data;
  },

  searchSimilar: async (params: {
    file?: File;
    embedding?: number[];
    top_k?: number;
    threshold?: number;
    video_id?: number;
    camera_id?: string;
  }): Promise<{ query_type: string; top_k: number; threshold: number | null; hits: FaceSearchHit[] }> => {
    const formData = new FormData();
    if (params.file) formData.append('file', params.file);
    if (params.embedding) formData.append('embedding', JSON.stringify(params.embedding));
    formData.append('top_k', String(params.top_k ?? 10));
    if (params.threshold != null) formData.append('threshold', String(params.threshold));
    if (params.video_id) formData.append('video_id', String(params.video_id));
    if (params.camera_id) formData.append('camera_id', params.camera_id);
    const response = await api.post('/cctv/search/similar', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return response.data;
  },

  getAnalytics: async (): Promise<CctvAnalytics> => {
    const response = await api.get<CctvAnalytics>('/cctv/analytics');
    return response.data;
  },
};