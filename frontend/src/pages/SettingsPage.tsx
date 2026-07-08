import { useEffect, useState } from 'react';
import {
  Box, Button, TextField, Typography, Alert, Stack, Paper, Divider,
} from '@mui/material';
import type { AppConfig } from '../types';
import { getSettings, updateSettings, testConnection, getToken, setToken } from '../api/client';

export default function SettingsPage() {
  const [cfg, setCfg] = useState<AppConfig | null>(null);
  const [token, setTokenState] = useState(getToken());
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [msg, setMsg] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  const loadSettings = () => {
    getSettings()
      .then(setCfg)
      .catch(() => setMsg({ type: 'error', text: '설정을 불러오지 못했습니다. API 토큰을 확인하세요.' }));
  };

  useEffect(() => { loadSettings(); }, []);

  const handleSaveToken = () => {
    setToken(token.trim());
    setMsg({ type: 'success', text: 'API 토큰을 저장했습니다.' });
    loadSettings();
  };

  const handleSave = async () => {
    if (!cfg) return;
    setSaving(true);
    setMsg(null);
    try {
      const updated = await updateSettings(cfg);
      setCfg(updated);
      setMsg({ type: 'success', text: 'Settings saved.' });
    } catch {
      setMsg({ type: 'error', text: 'Failed to save settings.' });
    }
    setSaving(false);
  };

  const handleTest = async () => {
    setTesting(true);
    setMsg(null);
    try {
      const result = await testConnection();
      if (result.ok) {
        setMsg({ type: 'success', text: `Connected. SeaweedFS ${result.version}` });
      } else {
        setMsg({ type: 'error', text: `Connection failed: ${result.error}` });
      }
    } catch {
      setMsg({ type: 'error', text: 'Connection test failed.' });
    }
    setTesting(false);
  };

  const update = (field: keyof AppConfig, value: string) => {
    if (!cfg) return;
    const numFields: (keyof AppConfig)[] = ['max_workers', 'retry_count', 'page_size', 'list_page_size', 'timeout'];
    setCfg({ ...cfg, [field]: numFields.includes(field) ? Number(value) || 0 : value });
  };

  return (
    <Box>
      <Typography variant="h5" gutterBottom>Settings</Typography>

      <Paper sx={{ p: 3, maxWidth: 600, mb: 2 }}>
        <Typography variant="subtitle1" gutterBottom>API 토큰</Typography>
        <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
          서버 기동 로그에 출력된 토큰을 입력하세요. 브라우저에만 저장됩니다.
        </Typography>
        <Stack direction="row" spacing={2}>
          <TextField
            label="API Token" type="password" value={token} fullWidth
            onChange={(e) => setTokenState(e.target.value)}
          />
          <Button variant="contained" onClick={handleSaveToken}>저장</Button>
        </Stack>
      </Paper>

      {msg && <Alert severity={msg.type} sx={{ maxWidth: 600, mb: 2 }}>{msg.text}</Alert>}

      {cfg && (
        <Paper sx={{ p: 3, maxWidth: 600 }}>
          <Stack spacing={2}>
            <TextField label="SeaweedFS Filer URL" value={cfg.filer_url} onChange={(e) => update('filer_url', e.target.value)} fullWidth />
            <Divider>경로 격리(허용 루트)</Divider>
            <TextField label="Download Base Dir" value={cfg.download_base_dir ?? ''} onChange={(e) => update('download_base_dir', e.target.value)} fullWidth helperText="비우면 경로 제한 없음" />
            <TextField label="Upload Base Dir" value={cfg.upload_base_dir ?? ''} onChange={(e) => update('upload_base_dir', e.target.value)} fullWidth helperText="비우면 경로 제한 없음" />
            <Divider>동작</Divider>
            <TextField label="Max Workers" type="number" value={cfg.max_workers} onChange={(e) => update('max_workers', e.target.value)} />
            <TextField label="Retry Count" type="number" value={cfg.retry_count} onChange={(e) => update('retry_count', e.target.value)} />
            <TextField label="Page Size (UI)" type="number" value={cfg.page_size} onChange={(e) => update('page_size', e.target.value)} />
            <TextField label="List Page Size (API)" type="number" value={cfg.list_page_size} onChange={(e) => update('list_page_size', e.target.value)} />
            <TextField label="Timeout (seconds)" type="number" value={cfg.timeout} onChange={(e) => update('timeout', e.target.value)} />

            <Stack direction="row" spacing={2}>
              <Button variant="contained" onClick={handleSave} disabled={saving}>
                {saving ? 'Saving...' : 'Save'}
              </Button>
              <Button variant="outlined" onClick={handleTest} disabled={testing}>
                {testing ? 'Testing...' : 'Test Connection'}
              </Button>
            </Stack>
          </Stack>
        </Paper>
      )}
    </Box>
  );
}
