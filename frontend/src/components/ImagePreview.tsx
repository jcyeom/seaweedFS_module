import { Dialog, DialogTitle, DialogContent, IconButton, Tooltip } from '@mui/material';
import CloseIcon from '@mui/icons-material/Close';
import DownloadIcon from '@mui/icons-material/Download';
import { previewUrl, downloadFileUrl } from '../api/client';

interface Props {
  folder: string;
  filename: string | null;
  onClose: () => void;
}

export default function ImagePreview({ folder, filename, onClose }: Props) {
  if (!filename) return null;

  return (
    <Dialog open maxWidth="md" fullWidth onClose={onClose}>
      <DialogTitle sx={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        {filename}
        <span>
          <Tooltip title="내 PC로 다운로드">
            <IconButton
              component="a"
              href={downloadFileUrl(folder, filename)}
              download={filename}
            >
              <DownloadIcon />
            </IconButton>
          </Tooltip>
          <IconButton onClick={onClose}><CloseIcon /></IconButton>
        </span>
      </DialogTitle>
      <DialogContent sx={{ textAlign: 'center' }}>
        <img
          src={previewUrl(folder, filename)}
          alt={filename}
          style={{ maxWidth: '100%', maxHeight: '70vh', objectFit: 'contain' }}
        />
      </DialogContent>
    </Dialog>
  );
}
