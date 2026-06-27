import { useState } from 'react';
import {
  Cpu,
  Sliders,
  Users,
  Bell,
  Plus,
  Trash2,
  Save,
} from 'lucide-react';

import Button from '@/components/ui/Button';
import Card, { CardHeader } from '@/components/ui/Card';
import StatusBadge from '@/components/ui/StatusBadge';
import { cn, initials } from '@/lib/utils';
import type { Role } from '@/types';

type Tab = 'ai' | 'thresholds' | 'users' | 'notifications';

const TABS: { key: Tab; label: string; icon: typeof Cpu }[] = [
  { key: 'ai', label: 'AI Models', icon: Cpu },
  { key: 'thresholds', label: 'Detection Thresholds', icon: Sliders },
  { key: 'users', label: 'Users', icon: Users },
  { key: 'notifications', label: 'Notifications', icon: Bell },
];

interface MockUser {
  id: string;
  fullName: string;
  email: string;
  role: Role;
  status: 'active' | 'inactive';
}

const USERS: MockUser[] = [
  { id: 'u1', fullName: 'Avery Reyes', email: 'areyes@sentinel.io', role: 'super_admin', status: 'active' },
  { id: 'u2', fullName: 'Jordan Park', email: 'jpark@sentinel.io', role: 'operator', status: 'active' },
  { id: 'u3', fullName: 'Sam Cohen', email: 'scohen@sentinel.io', role: 'analyst', status: 'active' },
  { id: 'u4', fullName: 'Riley Chen', email: 'rchen@sentinel.io', role: 'auditor', status: 'inactive' },
];

export default function Settings() {
  const [tab, setTab] = useState<Tab>('ai');

  return (
    <div className="space-y-5">
      <div>
        <h1 className="text-xl font-semibold text-white">Settings</h1>
        <p className="text-sm text-slate-400">Configure AI models, detection, users, and alerts.</p>
      </div>

      {/* Tabs */}
      <div className="flex flex-wrap gap-1 border-b border-white/[0.06]">
        {TABS.map((t) => (
          <button
            key={t.key}
            onClick={() => setTab(t.key)}
            className={cn(
              'btn-focus -mb-px flex items-center gap-2 border-b-2 px-4 py-2.5 text-sm transition-colors',
              tab === t.key
                ? 'border-brand-500 text-white'
                : 'border-transparent text-slate-400 hover:text-slate-200',
            )}
          >
            <t.icon size={15} /> {t.label}
          </button>
        ))}
      </div>

      {tab === 'ai' && <AIModelsTab />}
      {tab === 'thresholds' && <ThresholdsTab />}
      {tab === 'users' && <UsersTab />}
      {tab === 'notifications' && <NotificationsTab />}
    </div>
  );
}

function AIModelsTab() {
  const models = [
    { name: 'YOLOv8-Person', type: 'Object Detection', version: 'v8.2', enabled: true, accuracy: '94.2%' },
    { name: 'FaceNet-ResNet', type: 'Face Recognition', version: 'v2.1', enabled: true, accuracy: '97.8%' },
    { name: 'ALPR-Global', type: 'License Plate', version: 'v3.0', enabled: false, accuracy: '91.5%' },
    { name: 'Fire/Smoke-CNN', type: 'Anomaly Detection', version: 'v1.4', enabled: true, accuracy: '88.9%' },
  ];
  return (
    <Card>
      <CardHeader title="AI Models" subtitle="Active detection models across the platform" action={<Button size="sm"><Plus size={14} /> Add Model</Button>} />
      <div className="mt-4 space-y-2">
        {models.map((m) => (
          <div key={m.name} className="flex items-center justify-between rounded-lg border border-white/[0.06] px-4 py-3">
            <div className="flex items-center gap-3">
              <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-500/10 text-brand-400">
                <Cpu size={16} />
              </span>
              <div>
                <p className="text-sm font-medium text-slate-100">{m.name}</p>
                <p className="text-xs text-slate-500">{m.type} · {m.version} · {m.accuracy} accuracy</p>
              </div>
            </div>
            <Toggle defaultOn={m.enabled} />
          </div>
        ))}
      </div>
    </Card>
  );
}

function ThresholdsTab() {
  const [values, setValues] = useState({
    confidence: 0.75,
    loitering: 30,
    intrusion: 0.8,
    crowd: 8,
  });
  return (
    <Card>
      <CardHeader title="Detection Thresholds" subtitle="Fine-tune AI sensitivity" />
      <div className="mt-4 space-y-6">
        <Slider
          label="Minimum confidence"
          value={values.confidence}
          min={0}
          max={1}
          step={0.05}
          display={`${Math.round(values.confidence * 100)}%`}
          onChange={(v) => setValues({ ...values, confidence: v })}
        />
        <Slider
          label="Loitering duration (sec)"
          value={values.loitering}
          min={5}
          max={120}
          step={5}
          display={`${values.loitering}s`}
          onChange={(v) => setValues({ ...values, loitering: v })}
        />
        <Slider
          label="Intrusion sensitivity"
          value={values.intrusion}
          min={0}
          max={1}
          step={0.05}
          display={`${Math.round(values.intrusion * 100)}%`}
          onChange={(v) => setValues({ ...values, intrusion: v })}
        />
        <Slider
          label="Crowd size threshold"
          value={values.crowd}
          min={3}
          max={50}
          step={1}
          display={`${values.crowd} people`}
          onChange={(v) => setValues({ ...values, crowd: v })}
        />
      </div>
      <div className="mt-6 flex justify-end">
        <Button><Save size={14} /> Save thresholds</Button>
      </div>
    </Card>
  );
}

function UsersTab() {
  return (
    <Card>
      <CardHeader title="User Management" subtitle="Roles, access, and status" action={<Button size="sm"><Plus size={14} /> Invite User</Button>} />
      <div className="mt-4 overflow-x-auto scrollbar-thin">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-white/[0.06] text-left text-xs uppercase text-slate-500">
              <th className="px-3 py-2 font-medium">User</th>
              <th className="px-3 py-2 font-medium">Role</th>
              <th className="px-3 py-2 font-medium">Status</th>
              <th className="px-3 py-2"></th>
            </tr>
          </thead>
          <tbody>
            {USERS.map((u) => (
              <tr key={u.id} className="border-b border-white/[0.04]">
                <td className="px-3 py-3">
                  <div className="flex items-center gap-2.5">
                    <span className="flex h-8 w-8 items-center justify-center rounded-full bg-brand-500/20 text-xs font-semibold text-brand-300">
                      {initials(u.fullName)}
                    </span>
                    <div>
                      <p className="font-medium text-slate-100">{u.fullName}</p>
                      <p className="text-xs text-slate-500">{u.email}</p>
                    </div>
                  </div>
                </td>
                <td className="px-3 py-3">
                  <span className="rounded bg-white/5 px-2 py-0.5 text-xs capitalize text-slate-300">
                    {u.role.replace('_', ' ')}
                  </span>
                </td>
                <td className="px-3 py-3">
                  <StatusBadge status={u.status === 'active' ? 'online' : 'idle'} label={u.status} />
                </td>
                <td className="px-3 py-3 text-right">
                  <button className="btn-focus rounded p-1 text-slate-500 hover:bg-status-offline/10 hover:text-status-offline">
                    <Trash2 size={15} />
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function NotificationsTab() {
  const channels = [
    { key: 'email', label: 'Email', on: true },
    { key: 'slack', label: 'Slack', on: true },
    { key: 'sms', label: 'SMS', on: false },
    { key: 'webhook', label: 'Webhook', on: false },
  ];
  const triggers = [
    { label: 'Critical incidents', on: true },
    { label: 'Camera offline', on: true },
    { label: 'AI detection — high severity', on: true },
    { label: 'Daily summary digest', on: false },
  ];
  return (
    <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
      <Card>
        <CardHeader title="Channels" subtitle="Where to send alerts" />
        <div className="mt-4 space-y-2">
          {channels.map((c) => (
            <div key={c.key} className="flex items-center justify-between rounded-lg border border-white/[0.06] px-4 py-3">
              <span className="text-sm text-slate-200">{c.label}</span>
              <Toggle defaultOn={c.on} />
            </div>
          ))}
        </div>
      </Card>
      <Card>
        <CardHeader title="Triggers" subtitle="When to notify" />
        <div className="mt-4 space-y-2">
          {triggers.map((t) => (
            <div key={t.label} className="flex items-center justify-between rounded-lg border border-white/[0.06] px-4 py-3">
              <span className="text-sm text-slate-200">{t.label}</span>
              <Toggle defaultOn={t.on} />
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}

function Slider({
  label,
  value,
  min,
  max,
  step,
  display,
  onChange,
}: {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  display: string;
  onChange: (v: number) => void;
}) {
  return (
    <div>
      <div className="mb-1.5 flex items-center justify-between">
        <label className="text-sm text-slate-300">{label}</label>
        <span className="font-mono text-xs text-brand-400">{display}</span>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="h-1.5 w-full cursor-pointer appearance-none rounded-full bg-white/10 accent-brand-500"
      />
    </div>
  );
}

function Toggle({ defaultOn }: { defaultOn: boolean }) {
  const [on, setOn] = useState(defaultOn);
  return (
    <button
      onClick={() => setOn((o) => !o)}
      className={cn(
        'btn-focus relative h-5 w-9 rounded-full transition-colors',
        on ? 'bg-brand-500' : 'bg-white/15',
      )}
      aria-pressed={on}
    >
      <span
        className={cn(
          'absolute top-0.5 h-4 w-4 rounded-full bg-white transition-transform',
          on ? 'translate-x-4' : 'translate-x-0.5',
        )}
      />
    </button>
  );
}
