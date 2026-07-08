import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

const m = vi.hoisted(() => ({
  startDownload: vi.fn(),
  getStats: vi.fn(() => Promise.resolve({ folder: 'accept', total: 0, categories: [] })),
  getFolders: vi.fn(() => Promise.resolve(['accept', 'non_accept'])),
  cancelTask: vi.fn(),
  sseUrl: vi.fn(() => '/api/download/x/progress'),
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

  it('경로 격리 위반 시 서버 detail 에러를 표시한다', async () => {
    m.startDownload.mockRejectedValue({
      response: { data: { detail: '경로가 허용된 기준 디렉터리 밖입니다' } },
    });
    render(<DownloadPage />);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText('Local Download Path'), '/etc');
    await user.click(screen.getByRole('button', { name: /Start Download/ }));
    await waitFor(() => expect(screen.getByText(/기준 디렉터리 밖/)).toBeInTheDocument());
  });
});
