import { describe, it, expect, beforeEach, vi } from 'vitest';
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';

const m = vi.hoisted(() => ({
  listFiles: vi.fn(() => Promise.resolve({
    folder: 'accept', total: 1, page: 1, page_size: 100,
    files: [{ name: 'ABC_1_a.jpg', size: 10, category: 'ABC_1' }],
  })),
  getStats: vi.fn(() => Promise.resolve({ folder: 'accept', total: 1, categories: [] })),
  getFolders: vi.fn(() => Promise.resolve(['accept', 'non_accept'])),
  downloadFileUrl: vi.fn((folder: string, fn: string) => `/api/download/file/${folder}/${fn}?token=t1`),
  zipUrl: vi.fn(() => '/api/download/zip?remote_dir=accept&token=t1'),
  previewUrl: vi.fn(() => '/api/browse/accept/preview/x?token=t1'),
}));

vi.mock('../api/client', () => m);

import BrowsePage from './BrowsePage';

describe('BrowsePage 다운로드 연동', () => {
  beforeEach(() => { vi.clearAllMocks(); });

  it('파일 로드 후 ZIP 버튼이 활성화되고 zipUrl href로 다운로드를 트리거한다', async () => {
    let clickedHref: string | null = null;
    const clickSpy = vi
      .spyOn(HTMLAnchorElement.prototype, 'click')
      .mockImplementation(function (this: HTMLAnchorElement) {
        clickedHref = this.getAttribute('href');
      });

    render(<BrowsePage />);
    const user = userEvent.setup();

    const zipBtn = await screen.findByRole('button', { name: /ZIP/ });
    await waitFor(() => expect(zipBtn).not.toBeDisabled());

    await user.click(zipBtn);
    expect(m.zipUrl).toHaveBeenCalledWith('accept', undefined);
    expect(clickedHref).toBe('/api/download/zip?remote_dir=accept&token=t1');
    clickSpy.mockRestore();
  });

  it('파일 목록 로드 시 행별 다운로드 URL을 생성한다', async () => {
    render(<BrowsePage />);
    await waitFor(() =>
      expect(m.downloadFileUrl).toHaveBeenCalledWith('accept', 'ABC_1_a.jpg'),
    );
  });
});
