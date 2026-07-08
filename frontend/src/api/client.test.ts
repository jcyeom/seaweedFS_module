import { describe, it, expect, beforeEach, vi } from 'vitest';

// axios를 모킹하여 인터셉터 핸들러를 캡처한다. (vi.hoisted로 호이스팅 순서 보장)
const mocks = vi.hoisted(() => ({
  requestUse: vi.fn(),
  get: vi.fn(() => Promise.resolve({ data: {} })),
  post: vi.fn(() => Promise.resolve({ data: {} })),
  put: vi.fn(() => Promise.resolve({ data: {} })),
}));

vi.mock('axios', () => ({
  default: {
    create: () => ({
      get: mocks.get, post: mocks.post, put: mocks.put,
      interceptors: { request: { use: mocks.requestUse } },
    }),
  },
}));

import * as client from './client';

describe('client: token 저장', () => {
  beforeEach(() => localStorage.clear());

  it('getToken/setToken이 localStorage를 사용한다', () => {
    expect(client.getToken()).toBe('');
    client.setToken('abc');
    expect(client.getToken()).toBe('abc');
    expect(localStorage.getItem('swm_api_token')).toBe('abc');
  });
});

describe('client: URL 생성', () => {
  beforeEach(() => localStorage.clear());

  it('sseUrl이 토큰 쿼리를 포함한다', () => {
    client.setToken('t1');
    expect(client.sseUrl('upload', 'ID')).toBe('/api/upload/ID/progress?token=t1');
    expect(client.sseUrl('download', 'ID2')).toBe('/api/download/ID2/progress?token=t1');
  });

  it('토큰이 없으면 sseUrl에 쿼리가 없다', () => {
    expect(client.sseUrl('upload', 'ID')).toBe('/api/upload/ID/progress');
  });

  it('previewUrl이 파일명을 인코딩하고 토큰을 포함한다', () => {
    client.setToken('t1');
    const url = client.previewUrl('accept', 'a b.jpg');
    expect(url).toContain('/api/browse/accept/preview/a%20b.jpg');
    expect(url).toContain('token=t1');
  });

  it('downloadFileUrl이 다운로드 엔드포인트 + 토큰을 만든다', () => {
    client.setToken('t1');
    const url = client.downloadFileUrl('accept', 'a b.jpg');
    expect(url).toContain('/api/download/file/accept/a%20b.jpg');
    expect(url).toContain('token=t1');
  });

  it('zipUrl이 remote_dir/category/token 쿼리를 만든다', () => {
    client.setToken('t1');
    const url = client.zipUrl('accept', 'ABC_1');
    expect(url).toContain('/api/download/zip?');
    expect(url).toContain('remote_dir=accept');
    expect(url).toContain('category=ABC_1');
    expect(url).toContain('token=t1');
  });

  it('zipUrl은 category가 없으면 category 쿼리를 넣지 않는다', () => {
    const url = client.zipUrl('accept');
    expect(url).toContain('remote_dir=accept');
    expect(url).not.toContain('category=');
  });
});

describe('client: axios 인증 인터셉터', () => {
  beforeEach(() => localStorage.clear());

  it('토큰이 있으면 Authorization 헤더를 주입한다', () => {
    const interceptor = mocks.requestUse.mock.calls[0][0];
    client.setToken('tok');
    const cfg = interceptor({ headers: {} });
    expect(cfg.headers.Authorization).toBe('Bearer tok');
  });

  it('토큰이 없으면 헤더를 추가하지 않는다', () => {
    const interceptor = mocks.requestUse.mock.calls[0][0];
    const cfg = interceptor({ headers: {} });
    expect(cfg.headers.Authorization).toBeUndefined();
  });
});
