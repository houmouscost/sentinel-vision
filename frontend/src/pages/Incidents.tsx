import { useState } from 'react';
import { Plus, Filter, ShieldAlert } from 'lucide-react';
import { formatDistanceToNow } from 'date-fns';

import Button from '@/components/ui/Button';
import Card, { CardHeader } from '@/components/ui/Card';
import StatusBadge from '@/components/ui/StatusBadge';
import { cn } from '@/lib/utils';
import type { Incident } from '@/types';

const INCIDENTS: Incident[] = [
  {
    id: 'inc-1',
    reference: 'INC-2051',
    title: 'After-hours intrusion — Loading Bay',
    description: 'Unauthorized individual entered the loading bay at 02:14.',
    severity: 'critical',
    status: 'investigating',
    cameraIds: ['cam-002'],
    eventIds: ['evt-1'],
    assignedTo: 'A. Reyes',
    createdById: 'u-1',
    timeline: [],
    tags: ['intrusion', 'after-hours'],
    createdAt: new Date(Date.now() - 2 * 3600_000).toISOString(),
    updatedAt: new Date().toISOString(),
  },
  {
    id: 'inc-2',
    reference: 'INC-2050',
    title: 'Camera offline > 30min',
    description: 'Parking Lot West lost connectivity.',
    severity: 'high',
    status: 'open',
    cameraIds: ['cam-003'],
    eventIds: ['evt-2'],
    assignedTo: undefined,
    createdById: 'u-1',
    timeline: [],
    tags: ['infrastructure'],
    createdAt: new Date(Date.now() - 50 * 60_000).toISOString(),
    updatedAt: new Date().toISOString(),
  },
  {
    id: 'inc-3',
    reference: 'INC-2048',
    title: 'Loitering at Front Entrance',
    description: 'Vehicle parked outside entrance for 25 minutes.',
    severity: 'medium',
    status: 'resolved',
    cameraIds: ['cam-001'],
    eventIds: ['evt-3'],
    assignedTo: 'J. Park',
    createdById: 'u-1',
    timeline: [],
    tags: ['loitering'],
    createdAt: new Date(Date.now() - 5 * 3600_000).toISOString(),
    updatedAt: new Date(Date.now() - 2 * 3600_000).toISOString(),
  },
];

const STATUS_FLOW: Incident['status'][] = [
  'open',
  'investigating',
  'in_review',
  'resolved',
  'closed',
];

const severityTone: Record<Incident['severity'], 'error' | 'warning' | 'idle' | 'info'> = {
  critical: 'error',
  high: 'error',
  medium: 'warning',
  low: 'info',
};

export default function Incidents() {
  const [statusFilter, setStatusFilter] = useState<string>('all');

  const filtered =
    statusFilter === 'all'
      ? INCIDENTS
      : INCIDENTS.filter((i) => i.status === statusFilter);

  const counts = STATUS_FLOW.map((s) => ({
    status: s,
    count: INCIDENTS.filter((i) => i.status === s).length,
  }));

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">Incidents</h1>
          <p className="text-sm text-slate-400">Track and resolve security incidents.</p>
        </div>
        <Button>
          <Plus size={16} /> New Incident
        </Button>
      </div>

      {/* Workflow summary */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {counts.map((c) => (
          <Card key={c.status} flush className="p-4">
            <p className="text-xs uppercase tracking-wide text-slate-500">{c.status.replace('_', ' ')}</p>
            <p className="mt-1 text-2xl font-semibold text-white">{c.count}</p>
          </Card>
        ))}
      </div>

      {/* Filter */}
      <div className="flex items-center gap-3">
        <span className="flex items-center gap-1.5 text-xs text-slate-500">
          <Filter size={13} /> Status:
        </span>
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className="input-field w-auto"
        >
          <option value="all">All</option>
          {STATUS_FLOW.map((s) => (
            <option key={s} value={s}>{s.replace('_', ' ')}</option>
          ))}
          <option value="false_positive">False positive</option>
        </select>
      </div>

      {/* Incident cards */}
      <div className="space-y-3">
        {filtered.map((incident) => (
          <Card key={incident.id} className="hover:border-white/15">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <ShieldAlert size={16} className={cn(
                    incident.severity === 'critical' && 'text-status-offline',
                    incident.severity === 'high' && 'text-danger',
                    incident.severity === 'medium' && 'text-status-warning',
                    incident.severity === 'low' && 'text-status-info',
                  )} />
                  <span className="font-mono text-xs text-slate-500">{incident.reference}</span>
                  <StatusBadge tone={severityTone[incident.severity]} label={incident.severity} dot={false} />
                  <StatusBadge status={incident.status} dot={false} />
                </div>
                <h3 className="mt-2 text-sm font-semibold text-white">{incident.title}</h3>
                <p className="mt-1 text-sm text-slate-400">{incident.description}</p>
                <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-slate-500">
                  <span>Assigned: <span className="text-slate-300">{incident.assignedTo ?? 'Unassigned'}</span></span>
                  <span>·</span>
                  <span>Opened {formatDistanceToNow(new Date(incident.createdAt), { addSuffix: true })}</span>
                  {incident.tags.map((t) => (
                    <span key={t} className="rounded bg-white/5 px-1.5 py-0.5">{t}</span>
                  ))}
                </div>
              </div>
              <Button size="sm" variant="secondary">Open</Button>
            </div>
          </Card>
        ))}
      </div>
    </div>
  );
}
