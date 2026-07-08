import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

const m = vi.hoisted(() => ({
  startUpload: vi.fn(),
  getFolders: vi.fn(() => Promise.resolve(['accept', 'non_accept'])),
  cancelTask: vi.fn(),
  sseUrl: vi.fn(() => '/api/upload/x/progress'),
}));

vi.mock('../api/client', () => m);

import UploadPage from './UploadPage';

describe('UploadPage', () => {
  beforeEach(() => { vi.clearAllMocks(); });

  it('마운트 시 getFolders를 호출한다', async () => {
    m.getFolders.mockResolvedValue(['accept', 'non_accept']);
    render(<UploadPage />);
    await waitFor(() => expect(m.getFolders).toHaveBeenCalled());
  });

  it('시작 실패 시 서버 detail 에러를 표시한다', async () => {
    m.getFolders.mockResolvedValue(['accept']);
    m.startUpload.mockRejectedValue({ response: { data: { detail: '허용되지 않은 폴더입니다' } } });
    render(<UploadPage />);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText('Local Folder Path'), '/some/dir');
    await user.click(screen.getByRole('button', { name: /Start Upload/ }));
    await waitFor(() => expect(screen.getByText(/허용되지 않은 폴더/)).toBeInTheDocument());
  });

  it('경로 미입력 시 시작 버튼이 비활성화된다', async () => {
    m.getFolders.mockResolvedValue(['accept']);
    render(<UploadPage />);
    expect(screen.getByRole('button', { name: /Start Upload/ })).toBeDisabled();
  });
});
