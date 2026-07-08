import { describe, it, expect } from 'vitest';
import { render, screen } from '@testing-library/react';
import ImagePreview from './ImagePreview';

describe('ImagePreview', () => {
  it('filename이 null이면 렌더하지 않는다', () => {
    const { container } = render(
      <ImagePreview folder="accept" filename={null} onClose={() => {}} />,
    );
    expect(container).toBeEmptyDOMElement();
  });

  it('previewUrl 기반 img를 렌더한다', () => {
    render(<ImagePreview folder="accept" filename="pic.jpg" onClose={() => {}} />);
    const img = screen.getByRole('img');
    expect(img.getAttribute('src')).toContain('/api/browse/accept/preview/pic.jpg');
  });

  it('내 PC로 다운로드 링크를 렌더한다', () => {
    render(<ImagePreview folder="accept" filename="pic.jpg" onClose={() => {}} />);
    const link = screen.getByRole('link');
    expect(link.getAttribute('href')).toContain('/api/download/file/accept/pic.jpg');
  });
});
