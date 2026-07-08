import axios from 'axios';
import type { AppConfig, FileListResponse, StatsResponse, ConnectionTestResult } from '../types';

const TOKEN_KEY = 'swm_api_token';

export const getToken = () => localStorage.getItem(TOKEN_KEY) || '';
export const setToken = (t: string) => localStorage.setItem(TOKEN_KEY, t);

const api = axios.create({ baseURL: '/api' });

// 모든 요청에 Bearer 토큰 주입
api.interceptors.request.use((config) => {
  const t = getToken();
  if (t) config.headers.Authorization = `Bearer ${t}`;
  return config;
});

// EventSource(SSE)는 헤더를 실을 수 없어 쿼리 파라미터로 토큰 전달
export const sseUrl = (type: 'upload' | 'download', taskId: string) => {
  const t = getToken();
  const q = t ? `?token=${encodeURIComponent(t)}` : '';
  return `/api/${type}/${taskId}/progress${q}`;
};

// Settings
export const getSettings = () => api.get<AppConfig>('/settings').then(r => r.data);
export const updateSettings = (data: Partial<AppConfig>) => api.put<AppConfig>('/settings', data).then(r => r.data);
export const testConnection = () => api.get<ConnectionTestResult>('/settings/test').then(r => r.data);
export const getFolders = () => api.get<string[]>('/settings/folders').then(r => r.data);

// Browse
export const listFiles = (folder: string, page: number, pageSize: number, category?: string, search?: string) =>
  api.get<FileListResponse>(`/browse/${folder}`, { params: { page, page_size: pageSize, category, search } }).then(r => r.data);

export const getStats = (folder: string) =>
  api.get<StatsResponse>(`/browse/${folder}/stats`).then(r => r.data);

export const previewUrl = (folder: string, filename: string) => {
  const t = getToken();
  const q = t ? `?token=${encodeURIComponent(t)}` : '';
  return `/api/browse/${folder}/preview/${encodeURIComponent(filename)}${q}`;
};

// Upload
export const startUpload = (localDir: string, remoteDir: string, pattern: string) =>
  api.post<{ task_id: string }>('/upload/start', { local_dir: localDir, remote_dir: remoteDir, pattern }).then(r => r.data);

export const cancelTask = (type: 'upload' | 'download', taskId: string) =>
  api.post(`/${type}/${taskId}/cancel`);

// Download (브라우저/클라이언트 PC로 직접 다운로드 — 토큰 쿼리 포함)
export const downloadFileUrl = (folder: string, filename: string) => {
  const t = getToken();
  const q = t ? `?token=${encodeURIComponent(t)}` : '';
  return `/api/download/file/${folder}/${encodeURIComponent(filename)}${q}`;
};

export const zipUrl = (remoteDir: string, category?: string) => {
  const params = new URLSearchParams({ remote_dir: remoteDir });
  if (category) params.set('category', category);
  const t = getToken();
  if (t) params.set('token', t);
  return `/api/download/zip?${params.toString()}`;
};

// Download (서버 파일시스템에 저장하는 백그라운드 작업)
export const startDownload = (remoteDir: string, localDir: string, category?: string, skipExisting = true) =>
  api.post<{ task_id: string; file_count: number }>('/download/start', {
    remote_dir: remoteDir, local_dir: localDir, category: category || null, skip_existing: skipExisting,
  }).then(r => r.data);
