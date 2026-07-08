import { useEffect, useState } from 'react';
import {
  Box, Button, TextField, Typography, Paper, Stack, Checkbox, Alert,
  FormControl, InputLabel, Select, MenuItem, FormControlLabel,
} from '@mui/material';
import CloudDownloadIcon from '@mui/icons-material/CloudDownload';
import FolderZipIcon from '@mui/icons-material/FolderZip';
import ProgressPanel from '../components/ProgressPanel';
import { startDownload, getStats, getFolders, zipUrl } from '../api/client';
import type { CategoryStat } from '../types';

export default function DownloadPage() {
  const [remoteDir, setRemoteDir] = useState('accept');
  const [localDir, setLocalDir] = useState('');
  const [category, setCategory] = useState('');
  const [skipExisting, setSkipExisting] = useState(true);
  const [taskId, setTaskId] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [categories, setCategories] = useState<CategoryStat[]>([]);
  const [folders, setFolders] = useState<string[]>(['accept', 'non_accept']);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getFolders().then((f) => { if (f.length) setFolders(f); }).catch(() => {});
  }, []);

  useEffect(() => {
    getStats(remoteDir).then((d) => setCategories(d.categories)).catch(() => {});
  }, [remoteDir]);

  const handleStart = async () => {
    if (!localDir.trim()) return;
    setStarting(true);
    setError(null);
    try {
      const { task_id } = await startDownload(remoteDir, localDir, category || undefined, skipExisting);
      setTaskId(task_id);
    } catch (e: unknown) {
      const detail = (e as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setError(detail || '다운로드를 시작하지 못했습니다.');
    }
    setStarting(false);
  };

  const handleZipDownload = () => {
    const a = document.createElement('a');
    a.href = zipUrl(remoteDir, category || undefined);
    document.body.appendChild(a);
    a.click();
    a.remove();
  };

  return (
    <Box>
      <Typography variant="h5" gutterBottom>Download from SeaweedFS</Typography>
      <Paper sx={{ p: 3, maxWidth: 600 }}>
        <Stack spacing={2}>
          <FormControl fullWidth>
            <InputLabel>Remote Directory</InputLabel>
            <Select value={remoteDir} label="Remote Directory" onChange={(e) => { setRemoteDir(e.target.value); setCategory(''); }}>
              {folders.map((f) => (
                <MenuItem key={f} value={f}>{f}</MenuItem>
              ))}
            </Select>
          </FormControl>
          <FormControl fullWidth>
            <InputLabel>Category (optional)</InputLabel>
            <Select value={category} label="Category (optional)" onChange={(e) => setCategory(e.target.value)}>
              <MenuItem value="">All</MenuItem>
              {categories.map((c) => (
                <MenuItem key={c.category} value={c.category}>
                  {c.category} ({c.count.toLocaleString()})
                </MenuItem>
              ))}
            </Select>
          </FormControl>
          <Button
            variant="contained"
            startIcon={<FolderZipIcon />}
            onClick={handleZipDownload}
            size="large"
          >
            내 PC로 ZIP 다운로드
          </Button>
          <Typography variant="caption" color="text.secondary">
            선택한 폴더/카테고리 파일을 ZIP으로 묶어 이 브라우저(클라이언트 PC)로 내려받습니다.
          </Typography>

          <Typography variant="subtitle2" sx={{ mt: 1 }}>서버에 저장</Typography>
          <TextField
            label="Server Save Path (서버 경로)"
            value={localDir}
            onChange={(e) => setLocalDir(e.target.value)}
            placeholder="/home/jcyeom/work/safety/download"
            helperText="이 경로는 백엔드 서버의 디스크 경로입니다 (내 PC 아님)."
            fullWidth
          />
          <FormControlLabel
            control={<Checkbox checked={skipExisting} onChange={(e) => setSkipExisting(e.target.checked)} />}
            label="Skip existing files"
          />
          <Button
            variant="outlined"
            startIcon={<CloudDownloadIcon />}
            onClick={handleStart}
            disabled={starting || !localDir.trim()}
            size="large"
          >
            {starting ? 'Starting...' : '서버에 다운로드'}
          </Button>
        </Stack>
      </Paper>

      {error && <Alert severity="error" sx={{ mt: 2, maxWidth: 600 }}>{error}</Alert>}

      <ProgressPanel taskType="download" taskId={taskId} />
    </Box>
  );
}
