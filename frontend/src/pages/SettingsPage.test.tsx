import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

const m = vi.hoisted(() => ({
  getSettings: vi.fn(),
  updateSettings: vi.fn(),
  testConnection: vi.fn(),
  setToken: vi.fn(),
  getToken: vi.fn(() => ''),
}));

vi.mock('../api/client', () => m);

import SettingsPage from './SettingsPage';

const FULL_CFG = {
  filer_url: 'http://filer:1', max_workers: 16, retry_count: 3,
  page_size: 100, list_page_size: 1000, timeout: 30,
  download_base_dir: '', upload_base_dir: '',
};

describe('SettingsPage', () => {
  beforeEach(() => { vi.clearAllMocks(); });

  it('설정 로드 성공 시 filer_url 필드를 렌더한다', async () => {
    m.getSettings.mockResolvedValue(FULL_CFG);
    render(<SettingsPage />);
    await waitFor(() => expect(screen.getByDisplayValue('http://filer:1')).toBeInTheDocument());
  });

  it('설정 로드 실패 시 에러 메시지를 표시한다', async () => {
    m.getSettings.mockRejectedValue(new Error('401'));
    render(<SettingsPage />);
    await waitFor(() => expect(screen.getByText(/토큰을 확인/)).toBeInTheDocument());
  });

  it('토큰 저장 시 setToken을 호출한다', async () => {
    m.getSettings.mockRejectedValue(new Error('401'));
    render(<SettingsPage />);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText('API Token'), 'mytoken');
    await user.click(screen.getByRole('button', { name: '저장' }));
    expect(m.setToken).toHaveBeenCalledWith('mytoken');
  });
});
