import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

const m = vi.hoisted(() => ({
  startDownload: vi.fn(),
  getStats: vi.fn(() => Promise.resolve({ folder: 'accept', total: 0, categories: [] })),
  getFolders: vi.fn(() => Promise.resolve(['accept', 'non_accept'])),
  cancelTask: vi.fn(),
  sseUrl: vi.fn(() => '/api/download/x/progress'),
  zipUrl: vi.fn(() => '/api/download/zip?remote_dir=accept'),
}));

vi.mock('../api/client', () => m);

import DownloadPage from './DownloadPage';

describe('DownloadPage', () => {
  beforeEach(() => { vi.clearAllMocks(); });

  it('마운트 시 getFolders/getStats를 호출한다', async () => {
    render(<DownloadPage />);
    await waitFor(() => expect(m.getFolders).toHaveBeenCalled());
    await waitFor(() => expect(m.getStats).toHaveBeenCalledWith('accept'));
  });

  it('ZIP 다운로드 버튼이 zipUrl(remoteDir, category)을 호출한다', async () => {
    render(<DownloadPage />);
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: /ZIP 다운로드/ }));
    expect(m.zipUrl).toHaveBeenCalledWith('accept', undefined);
  });

  it('ZIP 버튼이 zipUrl href로 실제 다운로드(anchor click)를 트리거한다', async () => {
    m.zipUrl.mockReturnValue('/api/download/zip?remote_dir=accept&token=t1');
    let clickedHref: string | null = null;
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(function (this: HTMLAnchorElement) {
        clickedHref = this.getAttribute('href');
      });
    render(<DownloadPage />);
    const user = userEvent.setup();
    await user.click(screen.getByRole('button', { name: /ZIP 다운로드/ }));
    expect(clickSpy).toHaveBeenCalled();
    expect(clickedHref).toBe('/api/download/zip?remote_dir=accept&token=t1');
    clickSpy.mockRestore();
  });

  it('경로 격리 위반 시 서버 detail 에러를 표시한다', async () => {
    m.startDownload.mockRejectedValue({
      response: { data: { detail: '경로가 허용된 기준 디렉터리 밖입니다' } },
    });
    render(<DownloadPage />);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText(/Server Save Path/), '/etc');
    await user.click(screen.getByRole('button', { name: '서버에 다운로드' }));
    await waitFor(() => expect(screen.getByText(/기준 디렉터리 밖/)).toBeInTheDocument());
  });
});
