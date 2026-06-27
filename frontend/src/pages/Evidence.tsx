import { useState } from 'react';
import {
  UploadCloud,
  FileVideo,
  FileImage,
  FileText,
  Download,
  CheckCircle2,
  Loader2,
  X,
} from 'lucide-react';
import { formatDistanceToNow } from 'date-fns';

import Button from '@/components/ui/Button';
import Card, { CardHeader } from '@/components/ui/Card';
import StatusBadge from '@/components/ui/StatusBadge';
import { cn, formatBytes } from '@/lib/utils';
import type { Evidence as EvidenceItem } from '@/types';

const EVIDENCE: EvidenceItem[] = [
  {
    id: 'ev-1',
    incidentId: 'inc-1',
    cameraId: 'cam-002',
    name: 'loading-bay-intrusion-0214.mp4',
    type: 'video',
    status: 'ready',
    sizeBytes: 84_200_000,
    mimeType: 'video/mp4',
    url: '#',
    thumbnailUrl: '#',
    sha256: 'a3f9…b21c',
    uploadedById: 'u-1',
    reviewed: false,
    createdAt: new Date(Date.now() - 2 * 3600_000).toISOString(),
  },
  {
    id: 'ev-2',
    incidentId: 'inc-1',
    cameraId: 'cam-002',
    name: 'snapshot-person-021415.png',
    type: 'snapshot',
    status: 'ready',
    sizeBytes: 1_400_000,
    mimeType: 'image/png',
    url: '#',
    uploadedById: 'u-1',
    reviewed: true,
    createdAt: new Date(Date.now() - 3 * 3600_000).toISOString(),
  },
  {
    id: 'ev-3',
    name: 'incident-report-draft.pdf',
    type: 'document',
    status: 'processing',
    sizeBytes: 320_000,
    mimeType: 'application/pdf',
    url: '#',
    uploadedById: 'u-1',
    reviewed: false,
    createdAt: new Date(Date.now() - 25 * 60_000).toISOString(),
  },
  {
    id: 'ev-4',
    name: 'audio-log-channel-3.wav',
    type: 'audio',
    status: 'failed',
    sizeBytes: 12_000_000,
    mimeType: 'audio/wav',
    url: '#',
    uploadedById: 'u-1',
    reviewed: false,
    createdAt: new Date(Date.now() - 6 * 3600_000).toISOString(),
  },
];

const ICONS = {
  video: FileVideo,
  image: FileImage,
  snapshot: FileImage,
  document: FileText,
  audio: FileText,
};

export default function Evidence() {
  const [typeFilter, setTypeFilter] = useState('all');
  const [uploadOpen, setUploadOpen] = useState(false);
  const [dragOver, setDragOver] = useState(false);

  const filtered = EVIDENCE.filter((e) => typeFilter === 'all' || e.type === typeFilter);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">Evidence</h1>
          <p className="text-sm text-slate-400">
            Chain-of-custody evidence retention for audit and investigation.
          </p>
        </div>
        <Button onClick={() => setUploadOpen(true)}>
          <UploadCloud size={16} /> Upload
        </Button>
      </div>

      <div className="flex items-center gap-2">
        {['all', 'video', 'snapshot', 'document', 'audio'].map((t) => (
          <button
            key={t}
            onClick={() => setTypeFilter(t)}
            className={cn(
              'btn-focus rounded-full border px-3 py-1 text-xs capitalize transition-colors',
              typeFilter === t
                ? 'border-brand-500/40 bg-brand-500/10 text-brand-300'
                : 'border-white/10 text-slate-400 hover:bg-white/5',
            )}
          >
            {t}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
        {filtered.map((item) => {
          const Icon = ICONS[item.type] ?? FileText;
          return (
            <Card key={item.id} flush className="overflow-hidden">
              {/* Preview */}
              <div className="relative flex aspect-video items-center justify-center bg-black/50">
                <Icon size={28} className="text-slate-600" />
                <div className="absolute right-2 top-2">
                  <StatusBadge
                    tone={
                      item.status === 'ready'
                        ? 'online'
                        : item.status === 'processing'
                          ? 'warning'
                          : 'offline'
                    }
                    label={item.status}
                  />
                </div>
                {item.reviewed && (
                  <span className="absolute left-2 top-2 flex items-center gap-1 rounded bg-status-online/20 px-1.5 py-0.5 text-[10px] text-status-online">
                    <CheckCircle2 size={11} /> Reviewed
                  </span>
                )}
              </div>
              <div className="p-3">
                <p className="truncate text-sm font-medium text-slate-100">{item.name}</p>
                <p className="mt-1 text-xs text-slate-500">
                  {formatBytes(item.sizeBytes)} · {formatDistanceToNow(new Date(item.createdAt), { addSuffix: true })}
                </p>
                <div className="mt-3 flex items-center gap-2">
                  <Button size="sm" variant="secondary" className="flex-1">Review</Button>
                  <Button size="sm" variant="ghost" aria-label="Download">
                    <Download size={14} />
                  </Button>
                </div>
              </div>
            </Card>
          );
        })}
      </div>

      {/* Upload modal */}
      {uploadOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4">
          <div className="absolute inset-0 bg-black/70" onClick={() => setUploadOpen(false)} />
          <Card className="relative z-10 w-full max-w-lg animate-scale-in">
            <CardHeader
              title="Upload Evidence"
              action={
                <button onClick={() => setUploadOpen(false)} className="btn-focus rounded p-1 text-slate-400 hover:bg-white/5">
                  <X size={18} />
                </button>
              }
            />
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragOver(true);
              }}
              onDragLeave={() => setDragOver(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragOver(false);
              }}
              className={cn(
                'mt-4 flex flex-col items-center justify-center rounded-xl border-2 border-dashed py-12 text-center transition-colors',
                dragOver ? 'border-brand-500 bg-brand-500/5' : 'border-white/10',
              )}
            >
              <UploadCloud size={32} className="text-slate-500" />
              <p className="mt-3 text-sm text-slate-300">Drag &amp; drop files here</p>
              <p className="text-xs text-slate-500">or click to browse — MP4, PNG, PDF, WAV</p>
              <Button variant="outline" size="sm" className="mt-4">
                <Loader2 size={14} className="hidden" /> Browse files
              </Button>
            </div>
            <p className="mt-3 text-xs text-slate-500">
              All uploads are hashed (SHA-256) and logged for chain-of-custody.
            </p>
          </Card>
        </div>
      )}
    </div>
  );
}
