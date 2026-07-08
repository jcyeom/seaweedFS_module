import { describe, it, expect, beforeEach } from 'vitest';
import { render, screen, act } from '@testing-library/react';
import ProgressPanel from './ProgressPanel';

// jsdom에는 EventSource가 없으므로 모킹한다.
class MockEventSource {
  static instances: MockEventSource[] = [];
  url: string;
  onmessage: ((e: { data: string }) => void) | null = null;
  onerror: (() => void) | null = null;
  closed = false;
  constructor(url: string) {
    this.url = url;
    MockEventSource.instances.push(this);
  }
  close() { this.closed = true; }
  emit(obj: unknown) { this.onmessage?.({ data: JSON.stringify(obj) }); }
}

const last = () => MockEventSource.instances[MockEventSource.instances.length - 1];

beforeEach(() => {
  MockEventSource.instances = [];
  (globalThis as unknown as { EventSource: unknown }).EventSource = MockEventSource;
});

describe('ProgressPanel', () => {
  it('taskId가 없으면 아무것도 렌더하지 않는다', () => {
    const { container } = render(<ProgressPanel taskType="upload" taskId={null} />);
    expect(container).toBeEmptyDOMElement();
  });

  it('정상 진행 프레임을 렌더한다', () => {
    render(<ProgressPanel taskType="upload" taskId="T1" />);
    act(() => last().emit({
      task_id: 'T1', status: 'running', total: 10, completed: 4,
      failed: 1, skipped: 0, rate: 2, elapsed: 1.5, errors: [],
    }));
    expect(screen.getByText(/Task: T1/)).toBeInTheDocument();
    expect(screen.getByText('running')).toBeInTheDocument();
    expect(screen.getByText(/OK: 4/)).toBeInTheDocument();
  });

  it('에러 프레임을 경고로 표시하고 EventSource를 닫는다', () => {
    render(<ProgressPanel taskType="download" taskId="T2" />);
    act(() => last().emit({ error: 'task not found' }));
    expect(screen.getByText(/task not found/)).toBeInTheDocument();
    expect(last().closed).toBe(true);
  });

  it('필드 누락 프레임에서도 크래시하지 않는다 (방어적 렌더)', () => {
    render(<ProgressPanel taskType="upload" taskId="T3" />);
    act(() => last().emit({ task_id: 'T3', status: 'running' }));
    expect(screen.getByText(/Task: T3/)).toBeInTheDocument();
    expect(screen.getByText(/Total: 0/)).toBeInTheDocument();
  });

  it('종료 상태 프레임은 EventSource를 닫는다', () => {
    render(<ProgressPanel taskType="upload" taskId="T4" />);
    act(() => last().emit({
      task_id: 'T4', status: 'completed', total: 5, completed: 5,
      failed: 0, skipped: 0, rate: 1, elapsed: 2, errors: [],
    }));
    expect(screen.getByText('completed')).toBeInTheDocument();
    expect(last().closed).toBe(true);
  });
});
