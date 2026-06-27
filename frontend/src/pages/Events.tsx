import { useState } from 'react';
import { List, Clock, Filter, X } from 'lucide-react';
import { formatDistanceToNow } from 'date-fns';

import Card from '@/components/ui/Card';
import StatusBadge from '@/components/ui/StatusBadge';
import DataTable, { type DataTableColumn } from '@/components/ui/DataTable';
import { cn } from '@/lib/utils';
import type { SurveillanceEvent } from '@/types';

const EVENTS: SurveillanceEvent[] = [
  {
    id: 'evt-1',
    type: 'ai_detection',
    severity: 'high',
    title: 'Person detected in restricted zone',
    description: 'Loading Bay · after-hours intrusion',
    cameraId: 'cam-002',
    cameraName: 'Loading Bay',
    acknowledged: false,
    timestamp: new Date(Date.now() - 2 * 60_000).toISOString(),
  },
  {
    id: 'evt-2',
    type: 'camera_offline',
    severity: 'critical',
    title: 'Camera CAM-003 went offline',
    cameraId: 'cam-003',
    cameraName: 'Parking Lot West',
    acknowledged: false,
    timestamp: new Date(Date.now() - 18 * 60_000).toISOString(),
  },
  {
    id: 'evt-3',
    type: 'ai_detection',
    severity: 'medium',
    title: 'Vehicle loitering detected',
    cameraId: 'cam-001',
    cameraName: 'Front Entrance',
    acknowledged: true,
    timestamp: new Date(Date.now() - 45 * 60_000).toISOString(),
  },
  {
    id: 'evt-4',
    type: 'motion',
    severity: 'low',
    title: 'Motion at Lobby',
    cameraId: 'cam-005',
    cameraName: 'Lobby',
    acknowledged: true,
    timestamp: new Date(Date.now() - 90 * 60_000).toISOString(),
  },
  {
    id: 'evt-5',
    type: 'system',
    severity: 'info',
    title: 'AI model updated to v2.4.1',
    acknowledged: true,
    timestamp: new Date(Date.now() - 3 * 3600_000).toISOString(),
  },
];

const TYPE_LABELS: Record<string, string> = {
  ai_detection: 'AI Detection',
  motion: 'Motion',
  camera_offline: 'Camera Offline',
  camera_online: 'Camera Online',
  system: 'System',
  alert: 'Alert',
};

export default function Events() {
  const [view, setView] = useState<'table' | 'timeline'>('table');
  const [typeFilter, setTypeFilter] = useState('all');
  const [severityFilter, setSeverityFilter] = useState('all');
  const [selected, setSelected] = useState<SurveillanceEvent | null>(null);

  const filtered = EVENTS.filter(
    (e) =>
      (typeFilter === 'all' || e.type === typeFilter) &&
      (severityFilter === 'all' || e.severity === severityFilter),
  );

  const columns: DataTableColumn<SurveillanceEvent>[] = [
    {
      key: 'severity',
      header: 'Severity',
      sortable: true,
      width: '120px',
      render: (e) => <StatusBadge status={e.severity} />,
    },
    {
      key: 'title',
      header: 'Event',
      render: (e) => (
        <div className="min-w-0">
          <p className="truncate font-medium text-slate-100">{e.title}</p>
          {e.description && (
            <p className="truncate text-xs text-slate-500">{e.description}</p>
          )}
        </div>
      ),
    },
    {
      key: 'type',
      header: 'Type',
      width: '140px',
      render: (e) => (
        <span className="rounded bg-white/5 px-2 py-0.5 text-xs text-slate-300">
          {TYPE_LABELS[e.type] ?? e.type}
        </span>
      ),
    },
    {
      key: 'cameraName',
      header: 'Camera',
      width: '160px',
      render: (e) => <span className="text-slate-400">{e.cameraName ?? '—'}</span>,
    },
    {
      key: 'timestamp',
      header: 'When',
      width: '140px',
      sortable: true,
      render: (e) => (
        <span className="text-xs text-slate-500">
          {formatDistanceToNow(new Date(e.timestamp), { addSuffix: true })}
        </span>
      ),
    },
    {
      key: 'acknowledged',
      header: 'Status',
      width: '120px',
      render: (e) => (
        <StatusBadge tone={e.acknowledged ? 'idle' : 'warning'}>
          {e.acknowledged ? 'Acknowledged' : 'New'}
        </StatusBadge>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">Events</h1>
          <p className="text-sm text-slate-400">Audit log of all system and detection events.</p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex rounded-lg border border-white/10 p-0.5">
            <button
              onClick={() => setView('table')}
              className={cn(
                'btn-focus flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs',
                view === 'table' ? 'bg-white/10 text-white' : 'text-slate-400 hover:text-white',
              )}
            >
              <List size={14} /> Table
            </button>
            <button
              onClick={() => setView('timeline')}
              className={cn(
                'btn-focus flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs',
                view === 'timeline' ? 'bg-white/10 text-white' : 'text-slate-400 hover:text-white',
              )}
            >
              <Clock size={14} /> Timeline
            </button>
          </div>
        </div>
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-3">
        <span className="flex items-center gap-1.5 text-xs text-slate-500">
          <Filter size={13} /> Filter:
        </span>
        <select
          value={typeFilter}
          onChange={(e) => setTypeFilter(e.target.value)}
          className="input-field w-auto"
        >
          <option value="all">All types</option>
          {Object.entries(TYPE_LABELS).map(([k, v]) => (
            <option key={k} value={k}>{v}</option>
          ))}
        </select>
        <select
          value={severityFilter}
          onChange={(e) => setSeverityFilter(e.target.value)}
          className="input-field w-auto"
        >
          <option value="all">All severities</option>
          {['info', 'low', 'medium', 'high', 'critical'].map((s) => (
            <option key={s} value={s} className="capitalize">{s}</option>
          ))}
        </select>
      </div>

      {view === 'table' ? (
        <Card flush>
          <DataTable
            columns={columns}
            data={filtered}
            rowKey={(e) => e.id}
            onRowClick={setSelected}
            sortKey="timestamp"
            sortDir="desc"
            onSort={() => undefined}
          />
        </Card>
      ) : (
        <Card>
          <ol className="relative space-y-5 border-l border-white/10 pl-6">
            {filtered.map((e) => (
              <li key={e.id} className="relative">
                <span
                  className={cn(
                    'absolute -left-[27px] top-1.5 h-3 w-3 rounded-full border-2 border-surface-raised',
                    e.severity === 'critical' && 'bg-status-offline',
                    e.severity === 'high' && 'bg-danger',
                    e.severity === 'medium' && 'bg-status-warning',
                    e.severity === 'low' && 'bg-status-info',
                    e.severity === 'info' && 'bg-slate-500',
                  )}
                />
                <button
                  onClick={() => setSelected(e)}
                  className="w-full text-left"
                >
                  <div className="flex items-center gap-2">
                    <span className="text-sm font-medium text-slate-100">{e.title}</span>
                    <StatusBadge status={e.severity} dot={false} />
                  </div>
                  <p className="mt-0.5 text-xs text-slate-500">
                    {e.cameraName ?? 'System'} ·{' '}
                    {formatDistanceToNow(new Date(e.timestamp), { addSuffix: true })}
                  </p>
                </button>
              </li>
            ))}
          </ol>
        </Card>
      )}

      {/* Detail drawer */}
      {selected && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <div className="absolute inset-0 bg-black/60" onClick={() => setSelected(null)} />
          <div className="relative h-full w-full max-w-md animate-slide-up overflow-y-auto scrollbar-thin border-l border-white/10 bg-surface-raised p-6">
            <div className="flex items-start justify-between">
              <div>
                <StatusBadge status={selected.severity} />
                <h2 className="mt-3 text-lg font-semibold text-white">{selected.title}</h2>
                <p className="mt-1 text-sm text-slate-400">{selected.description}</p>
              </div>
              <button onClick={() => setSelected(null)} className="btn-focus rounded-md p-1 text-slate-400 hover:bg-white/5">
                <X size={18} />
              </button>
            </div>

            <dl className="mt-6 space-y-3 text-sm">
              <Detail label="Type" value={TYPE_LABELS[selected.type] ?? selected.type} />
              <Detail label="Camera" value={selected.cameraName ?? '—'} />
              <Detail label="Acknowledged" value={selected.acknowledged ? 'Yes' : 'No'} />
              <Detail
                label="Timestamp"
                value={new Date(selected.timestamp).toLocaleString()}
              />
            </dl>

            <div className="mt-6 flex gap-2">
              <button className="btn-focus rounded-lg bg-brand-500 px-3 py-2 text-sm font-medium text-white hover:bg-brand-600">
                Acknowledge
              </button>
              <button className="btn-focus rounded-lg border border-white/10 px-3 py-2 text-sm text-slate-300 hover:bg-white/5">
                Create incident
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

function Detail({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-center justify-between border-b border-white/[0.04] pb-2">
      <dt className="text-slate-500">{label}</dt>
      <dd className="font-medium text-slate-200">{value}</dd>
    </div>
  );
}
