import { useMemo, useState } from 'react';
import {
  Plus,
  Search,
  Video,
  Wifi,
  Trash2,
  Plug,
  Loader2,
} from 'lucide-react';

import Button from '@/components/ui/Button';
import Card from '@/components/ui/Card';
import Modal from '@/components/ui/Modal';
import StatusBadge from '@/components/ui/StatusBadge';
import { useCameras, useUpsertCamera, useDeleteCamera, useTestCameraConnection } from '@/hooks/useCameras';
import { cn } from '@/lib/utils';
import type { Camera } from '@/types';

const SEED_CAMERAS: Camera[] = [
  {
    id: 'cam-001',
    name: 'Front Entrance',
    location: 'Building A · Main',
    type: 'ip',
    status: 'online',
    streamUrl: 'rtsp://10.0.1.20:554/stream1',
    resolution: '1920x1080',
    fps: 30,
    aiEnabled: true,
    recording: true,
    latencyMs: 42,
    tags: ['entrance', 'perimeter'],
    zone: 'Zone A',
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
  },
  {
    id: 'cam-002',
    name: 'Loading Bay',
    location: 'Warehouse · North',
    type: 'ptz',
    status: 'warning',
    streamUrl: 'rtsp://10.0.1.21:554/stream1',
    resolution: '1920x1080',
    fps: 25,
    aiEnabled: true,
    recording: true,
    latencyMs: 180,
    tags: ['loading', 'warehouse'],
    zone: 'Zone B',
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
  },
  {
    id: 'cam-003',
    name: 'Parking Lot West',
    location: 'Exterior · West',
    type: 'thermal',
    status: 'offline',
    streamUrl: 'rtsp://10.0.1.22:554/stream1',
    aiEnabled: false,
    recording: false,
    tags: ['parking', 'exterior'],
    zone: 'Zone C',
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
  },
  {
    id: 'cam-004',
    name: 'Server Room',
    location: 'Building B · L1',
    type: 'ip',
    status: 'online',
    streamUrl: 'rtsp://10.0.1.23:554/stream1',
    resolution: '1280x720',
    fps: 15,
    aiEnabled: true,
    recording: true,
    latencyMs: 28,
    tags: ['restricted', 'interior'],
    zone: 'Zone A',
    createdAt: new Date().toISOString(),
    updatedAt: new Date().toISOString(),
  },
];

type Draft = Partial<Camera> & { name?: string; streamUrl?: string };

const EMPTY_DRAFT: Draft = {
  name: '',
  location: '',
  type: 'ip',
  streamUrl: 'rtsp://',
  resolution: '1920x1080',
  fps: 30,
  aiEnabled: true,
  recording: false,
  tags: [],
  zone: 'Zone A',
};

export default function Cameras() {
  const { data } = useCameras();
  const cameras = data?.items ?? SEED_CAMERAS;

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('all');
  const [modalOpen, setModalOpen] = useState(false);
  const [draft, setDraft] = useState<Draft>(EMPTY_DRAFT);
  const [testing, setTesting] = useState(false);
  const [testResult, setTestResult] = useState<string | null>(null);

  const upsert = useUpsertCamera();
  const remove = useDeleteCamera();
  const testConn = useTestCameraConnection();

  const filtered = useMemo(
    () =>
      cameras.filter((c) => {
        const matchesSearch =
          !search ||
          c.name.toLowerCase().includes(search.toLowerCase()) ||
          c.location.toLowerCase().includes(search.toLowerCase());
        const matchesStatus = statusFilter === 'all' || c.status === statusFilter;
        return matchesSearch && matchesStatus;
      }),
    [cameras, search, statusFilter],
  );

  function openCreate() {
    setDraft(EMPTY_DRAFT);
    setTestResult(null);
    setModalOpen(true);
  }

  function openEdit(camera: Camera) {
    setDraft({ ...camera, password: '' });
    setTestResult(null);
    setModalOpen(true);
  }

  async function handleTest() {
    setTesting(true);
    setTestResult(null);
    try {
      const res = await testConn.mutateAsync({
        streamUrl: draft.streamUrl ?? '',
        username: draft.username,
        password: draft.password,
      });
      setTestResult(
        res.ok
          ? `Connected in ${res.latencyMs}ms`
          : `Failed: ${res.message ?? 'unreachable'}`,
      );
    } catch {
      setTestResult('Connection failed');
    } finally {
      setTesting(false);
    }
  }

  async function handleSave() {
    await upsert.mutateAsync(draft as Camera);
    setModalOpen(false);
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">Cameras</h1>
          <p className="text-sm text-slate-400">
            Manage video sources, AI detection, and RTSP configuration.
          </p>
        </div>
        <Button onClick={openCreate}>
          <Plus size={16} /> Add Camera
        </Button>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="relative max-w-xs flex-1">
          <Search size={16} className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
          <input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search cameras…"
            className="input-field pl-9"
          />
        </div>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="input-field w-auto"
        >
          <option value="all">All status</option>
          <option value="online">Online</option>
          <option value="offline">Offline</option>
          <option value="warning">Warning</option>
        </select>
      </div>

      {/* Grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
        {filtered.map((camera) => (
          <Card key={camera.id} className="group p-0">
            {/* Video preview placeholder */}
            <div className="relative flex aspect-video items-center justify-center overflow-hidden rounded-t-xl bg-black/60">
              <Video size={28} className="text-slate-600" />
              {camera.recording && (
                <span className="absolute left-3 top-3 inline-flex items-center gap-1.5 rounded bg-black/60 px-1.5 py-0.5 text-[10px] font-medium text-status-offline">
                  <span className="rec-dot" /> REC
                </span>
              )}
              <div className="absolute right-3 top-3">
                <StatusBadge status={camera.status} />
              </div>
            </div>

            <div className="p-4">
              <div className="flex items-start justify-between">
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-white">
                    {camera.name}
                  </p>
                  <p className="truncate text-xs text-slate-400">
                    {camera.location}
                  </p>
                </div>
                <span className="rounded bg-white/5 px-1.5 py-0.5 text-[10px] uppercase text-slate-400">
                  {camera.type}
                </span>
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-3 text-[11px] text-slate-500">
                <span className="flex items-center gap-1">
                  <Wifi size={12} /> {camera.latencyMs ?? '—'}ms
                </span>
                <span>{camera.resolution ?? '—'}</span>
                <span>{camera.fps ?? '—'} fps</span>
                {camera.aiEnabled && (
                  <span className="rounded bg-brand-500/10 px-1.5 py-0.5 text-brand-400">
                    AI ON
                  </span>
                )}
              </div>

              <div className="mt-4 flex items-center gap-2">
                <Button size="sm" variant="secondary" onClick={() => openEdit(camera)}>
                  Edit
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  onClick={() => remove.mutate(camera.id)}
                  className="text-status-offline hover:bg-status-offline/10"
                >
                  <Trash2 size={14} />
                </Button>
              </div>
            </div>
          </Card>
        ))}
      </div>

      {filtered.length === 0 && (
        <div className="rounded-xl border border-dashed border-white/10 py-16 text-center text-sm text-slate-500">
          No cameras match your filters.
        </div>
      )}

      {/* Add / Edit modal */}
      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        size="lg"
        title={draft.id ? 'Edit Camera' : 'Add Camera'}
        description="Configure the RTSP stream source and AI detection."
        footer={
          <>
            <Button variant="ghost" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button onClick={handleSave} loading={upsert.isPending}>
              {draft.id ? 'Save changes' : 'Add camera'}
            </Button>
          </>
        }
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Name">
            <input
              className="input-field"
              value={draft.name ?? ''}
              onChange={(e) => setDraft({ ...draft, name: e.target.value })}
              placeholder="Front Entrance"
            />
          </Field>
          <Field label="Location">
            <input
              className="input-field"
              value={draft.location ?? ''}
              onChange={(e) => setDraft({ ...draft, location: e.target.value })}
              placeholder="Building A · Main"
            />
          </Field>
          <Field label="Stream URL (RTSP / HTTP)">
            <input
              className="input-field font-mono text-xs"
              value={draft.streamUrl ?? ''}
              onChange={(e) => setDraft({ ...draft, streamUrl: e.target.value })}
              placeholder="rtsp://10.0.1.20:554/stream1"
            />
          </Field>
          <Field label="Type">
            <select
              className="input-field"
              value={draft.type}
              onChange={(e) => setDraft({ ...draft, type: e.target.value as Camera['type'] })}
            >
              {['ip', 'rtsp', 'ptz', 'thermal', 'usb', 'analog'].map((t) => (
                <option key={t} value={t}>
                  {t.toUpperCase()}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Username">
            <input
              className="input-field"
              value={draft.username ?? ''}
              onChange={(e) => setDraft({ ...draft, username: e.target.value })}
            />
          </Field>
          <Field label="Password">
            <input
              type="password"
              className="input-field"
              value={draft.password ?? ''}
              onChange={(e) => setDraft({ ...draft, password: e.target.value })}
              placeholder="••••••••"
            />
          </Field>
          <Field label="Resolution">
            <input
              className="input-field"
              value={draft.resolution ?? ''}
              onChange={(e) => setDraft({ ...draft, resolution: e.target.value })}
            />
          </Field>
          <Field label="FPS">
            <input
              type="number"
              className="input-field"
              value={draft.fps ?? 30}
              onChange={(e) => setDraft({ ...draft, fps: Number(e.target.value) })}
            />
          </Field>
        </div>

        <label className="mt-4 flex items-center gap-2 text-sm text-slate-300">
          <input
            type="checkbox"
            checked={!!draft.aiEnabled}
            onChange={(e) => setDraft({ ...draft, aiEnabled: e.target.checked })}
            className="h-4 w-4 rounded border-white/20 bg-surface-base accent-brand-500"
          />
          Enable AI detection on this camera
        </label>

        <div className="mt-4 flex items-center gap-3 border-t border-white/[0.06] pt-4">
          <Button variant="outline" size="sm" onClick={handleTest} disabled={testing}>
            {testing ? <Loader2 size={14} className="animate-spin" /> : <Plug size={14} />}
            Test Connection
          </Button>
          {testResult && (
            <span
              className={cn(
                'text-xs',
                testResult.startsWith('Connected') ? 'text-status-online' : 'text-status-offline',
              )}
            >
              {testResult}
            </span>
          )}
        </div>
      </Modal>
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1.5 block text-xs font-medium text-slate-300">{label}</span>
      {children}
    </label>
  );
}
