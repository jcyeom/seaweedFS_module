import { useEffect, useRef, useState } from 'react';
import { LinearProgress, Typography, Paper, Alert, Button, Chip, Stack } from '@mui/material';
import type { TaskState } from '../types';
import { cancelTask, sseUrl } from '../api/client';

interface Props {
  taskType: 'upload' | 'download';
  taskId: string | null;
}

const TERMINAL = ['completed', 'cancelled', 'failed'];

export default function ProgressPanel({ taskType, taskId }: Props) {
  const [state, setState] = useState<TaskState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const esRef = useRef<EventSource | null>(null);

  useEffect(() => {
    if (!taskId) return;
    setState(null);
    setError(null);
    const es = new EventSource(sseUrl(taskType, taskId));
    esRef.current = es;
    es.onmessage = (e) => {
      const data = JSON.parse(e.data);
      if (data && data.error) {
        setError(String(data.error));
        es.close();
        return;
      }
      setState(data as TaskState);
      if (TERMINAL.includes(data.status)) {
        es.close();
      }
    };
    es.onerror = () => es.close();
    return () => es.close();
  }, [taskId, taskType]);

  if (!taskId) return null;

  if (error) {
    return (
      <Paper sx={{ p: 2, mt: 2 }}>
        <Alert severity="warning">진행 상황을 불러올 수 없습니다: {error}</Alert>
      </Paper>
    );
  }

  if (!state) return null;

  const total = state.total ?? 0;
  const completed = state.completed ?? 0;
  const failed = state.failed ?? 0;
  const skipped = state.skipped ?? 0;
  const errors = state.errors ?? [];
  const pct = total > 0 ? ((completed + failed + skipped) / total) * 100 : 0;
  const done = TERMINAL.includes(state.status);

  const handleCancel = () => {
    cancelTask(taskType, taskId);
  };

  return (
    <Paper sx={{ p: 2, mt: 2 }}>
      <Stack direction="row" sx={{ mb: 1, justifyContent: 'space-between', alignItems: 'center' }}>
        <Typography variant="subtitle1">
          Task: {state.task_id}
        </Typography>
        <Chip
          label={state.status}
          size="small"
          color={
            state.status === 'completed' ? 'success' :
            state.status === 'running' ? 'info' :
            state.status === 'failed' ? 'error' :
            state.status === 'cancelled' ? 'warning' : 'default'
          }
        />
      </Stack>

      <LinearProgress variant="determinate" value={Math.min(pct, 100)} sx={{ height: 10, borderRadius: 1, mb: 1 }} />

      <Stack direction="row" spacing={3} sx={{ flexWrap: 'wrap', gap: 1 }}>
        <Typography variant="body2">Total: {total.toLocaleString()}</Typography>
        <Typography variant="body2" color="success.main">OK: {completed.toLocaleString()}</Typography>
        {skipped > 0 && <Typography variant="body2" color="text.secondary">Skip: {skipped.toLocaleString()}</Typography>}
        {failed > 0 && <Typography variant="body2" color="error">Fail: {failed.toLocaleString()}</Typography>}
        <Typography variant="body2">{state.rate ?? 0} files/s</Typography>
        <Typography variant="body2">{(state.elapsed ?? 0).toFixed(1)}s</Typography>
      </Stack>

      {!done && (
        <Button variant="outlined" color="warning" size="small" sx={{ mt: 1 }} onClick={handleCancel}>
          Cancel
        </Button>
      )}

      {errors.length > 0 && (
        <Alert severity="error" sx={{ mt: 1, maxHeight: 150, overflow: 'auto' }}>
          {errors.map((e, i) => <div key={i}>{e}</div>)}
        </Alert>
      )}
    </Paper>
  );
}
