import { useEffect, useState } from 'react';
import {
  Box, Button, TextField, Typography, Paper, Stack, Alert,
  FormControl, InputLabel, Select, MenuItem,
} from '@mui/material';
import CloudUploadIcon from '@mui/icons-material/CloudUpload';
import ProgressPanel from '../components/ProgressPanel';
import { startUpload, getFolders } from '../api/client';

export default function UploadPage() {
  const [localDir, setLocalDir] = useState('');
  const [remoteDir, setRemoteDir] = useState('accept');
  const [pattern, setPattern] = useState('*.jpg');
  const [taskId, setTaskId] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [folders, setFolders] = useState<string[]>(['accept', 'non_accept']);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getFolders().then((f) => { if (f.length) setFolders(f); }).catch(() => {});
  }, []);

  const handleStart = async () => {
    if (!localDir.trim()) return;
    setStarting(true);
    setError(null);
    try {
      const { task_id } = await startUpload(localDir, remoteDir, pattern);
      setTaskId(task_id);
    } catch (e: unknown) {
      const detail = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(detail || '업로드를 시작하지 못했습니다.');
    }
    setStarting(false);
  };

  return (
    <Box>
      <Typography variant="h5" gutterBottom>Upload to SeaweedFS</Typography>
      <Paper sx={{ p: 3, maxWidth: 600 }}>
        <Stack spacing={2}>
          <TextField
            label="Local Folder Path"
            value={localDir}
            onChange={(e) => setLocalDir(e.target.value)}
            placeholder="/home/jcyeom/work/safety/260410_organized/accept"
            fullWidth
          />
          <FormControl fullWidth>
            <InputLabel>Remote Directory</InputLabel>
            <Select value={remoteDir} label="Remote Directory" onChange={(e) => setRemoteDir(e.target.value)}>
              {folders.map((f) => (
                <MenuItem key={f} value={f}>{f}</MenuItem>
              ))}
            </Select>
          </FormControl>
          <TextField label="File Pattern" value={pattern} onChange={(e) => setPattern(e.target.value)} />
          <Button
            variant="contained"
            startIcon={<CloudUploadIcon />}
            onClick={handleStart}
            disabled={starting || !localDir.trim()}
            size="large"
          >
            {starting ? 'Starting...' : 'Start Upload'}
          </Button>
        </Stack>
      </Paper>

      {error && <Alert severity="error" sx={{ mt: 2, maxWidth: 600 }}>{error}</Alert>}

      <ProgressPanel taskType="upload" taskId={taskId} />
    </Box>
  );
}
