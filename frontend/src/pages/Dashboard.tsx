import { useMemo } from 'react';
import {
  Activity,
  Camera as CameraIcon,
  Cpu,
  HardDrive,
  ShieldAlert,
} from 'lucide-react';
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import KpiCard from '@/components/ui/KpiCard';
import Card, { CardHeader } from '@/components/ui/Card';
import StatusBadge from '@/components/ui/StatusBadge';
import { useWebSocketEffect } from '@/hooks/useWebSocket';

const SEED_TREND = Array.from({ length: 24 }, (_, h) => ({
  time: `${String(h).padStart(2, '0')}:00`,
  detections:
    Math.round(20 + 40 * Math.sin((h / 24) * Math.PI * 2) + (h % 5) * 6),
  incidents: Math.max(0, Math.round((h % 7) - 2)),
}));

const SEED_PIE = [
  { label: 'Person', value: 1240, color: '#3366ff' },
  { label: 'Vehicle', value: 860, color: '#22c55e' },
  { label: 'Intrusion', value: 312, color: '#f59e0b' },
  { label: 'Loitering', value: 198, color: '#8b5cf6' },
  { label: 'Other', value: 144, color: '#64748b' },
];

export default function Dashboard() {
  // Subscribe to realtime detections so the count can react (placeholder logic).
  useWebSocketEffect('detection:created', () => {
    /* increment a counter / invalidate query in real integration */
  });

  const totalDetections = useMemo(
    () => SEED_PIE.reduce((sum, p) => sum + p.value, 0),
    [],
  );

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold text-white">Dashboard</h1>
        <p className="text-sm text-slate-400">
          Real-time overview of your surveillance estate.
        </p>
      </div>

      {/* KPI grid */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Active Cameras"
          value="38 / 42"
          hint="4 offline"
          icon={CameraIcon}
          trend={2.4}
          trendCaption="vs last week"
        />
        <KpiCard
          label="Detections Today"
          value="2,754"
          icon={Activity}
          iconClassName="bg-status-online/10 text-status-online"
          trend={12.1}
          trendCaption="vs yesterday"
        />
        <KpiCard
          label="Open Incidents"
          value="7"
          hint="2 critical"
          icon={ShieldAlert}
          iconClassName="bg-status-offline/10 text-status-offline"
          trend={-8.3}
          trendCaption="vs last week"
        />
        <KpiCard
          label="System Health"
          value="98.6%"
          icon={Cpu}
          iconClassName="bg-status-info/10 text-status-info"
          trend={0.4}
          trendCaption="uptime"
        />
      </div>

      {/* Charts row */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader
            title="Detection Trend"
            subtitle="Detections & incidents over the last 24h"
            action={
              <StatusBadge tone="online" label="Live" dot />
            }
          />
          <div className="mt-4 h-72">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={SEED_TREND} margin={{ top: 4, right: 8, left: -16, bottom: 0 }}>
                <defs>
                  <linearGradient id="detFill" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#3366ff" stopOpacity={0.35} />
                    <stop offset="100%" stopColor="#3366ff" stopOpacity={0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.08)" />
                <XAxis
                  dataKey="time"
                  tick={{ fill: '#64748b', fontSize: 11 }}
                  tickLine={false}
                  axisLine={false}
                  interval={3}
                />
                <YAxis
                  tick={{ fill: '#64748b', fontSize: 11 }}
                  tickLine={false}
                  axisLine={false}
                />
                <Tooltip
                  contentStyle={{
                    background: '#111620',
                    border: '1px solid rgba(255,255,255,0.1)',
                    borderRadius: 8,
                    fontSize: 12,
                  }}
                  labelStyle={{ color: '#e2e8f0' }}
                />
                <Area
                  type="monotone"
                  dataKey="detections"
                  stroke="#3366ff"
                  strokeWidth={2}
                  fill="url(#detFill)"
                />
                <Area
                  type="monotone"
                  dataKey="incidents"
                  stroke="#f59e0b"
                  strokeWidth={2}
                  fillOpacity={0}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Detections by Class"
            subtitle={`${totalDetections.toLocaleString()} total`}
          />
          <div className="mt-2 h-72">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={SEED_PIE}
                  dataKey="value"
                  nameKey="label"
                  innerRadius={55}
                  outerRadius={85}
                  paddingAngle={2}
                  stroke="none"
                >
                  {SEED_PIE.map((entry) => (
                    <Cell key={entry.label} fill={entry.color} />
                  ))}
                </Pie>
                <Tooltip
                  contentStyle={{
                    background: '#111620',
                    border: '1px solid rgba(255,255,255,0.1)',
                    borderRadius: 8,
                    fontSize: 12,
                  }}
                />
                <Legend
                  iconType="circle"
                  wrapperStyle={{ fontSize: 11, color: '#94a3b8' }}
                />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Storage + recent activity */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader title="Storage" subtitle="Evidence retention" />
          <div className="mt-4 flex items-center gap-4">
            <Gauge value={62} label="Used" />
            <div className="flex-1 space-y-3 text-sm">
              <StorageRow icon={HardDrive} label="Used" value="6.2 TB" tone="info" />
              <StorageRow icon={HardDrive} label="Free" value="3.8 TB" tone="online" />
              <StorageRow icon={HardDrive} label="Total" value="10 TB" tone="idle" />
            </div>
          </div>
        </Card>

        <Card className="lg:col-span-2">
          <CardHeader
            title="Activity by Hour"
            subtitle="Events per hour"
          />
          <div className="mt-4 h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={SEED_TREND} margin={{ top: 4, right: 8, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.08)" vertical={false} />
                <XAxis
                  dataKey="time"
                  tick={{ fill: '#64748b', fontSize: 11 }}
                  tickLine={false}
                  axisLine={false}
                  interval={3}
                />
                <YAxis
                  tick={{ fill: '#64748b', fontSize: 11 }}
                  tickLine={false}
                  axisLine={false}
                />
                <Tooltip
                  cursor={{ fill: 'rgba(255,255,255,0.03)' }}
                  contentStyle={{
                    background: '#111620',
                    border: '1px solid rgba(255,255,255,0.1)',
                    borderRadius: 8,
                    fontSize: 12,
                  }}
                />
                <Bar dataKey="detections" fill="#3366ff" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>
    </div>
  );
}

function Gauge({ value, label }: { value: number; label: string }) {
  const radius = 42;
  const circ = 2 * Math.PI * radius;
  const offset = circ - (value / 100) * circ;
  return (
    <div className="relative h-28 w-28 shrink-0">
      <svg className="h-full w-full -rotate-90" viewBox="0 0 100 100">
        <circle cx="50" cy="50" r={radius} fill="none" stroke="rgba(148,163,184,0.12)" strokeWidth="8" />
        <circle
          cx="50"
          cy="50"
          r={radius}
          fill="none"
          stroke="#3366ff"
          strokeWidth="8"
          strokeLinecap="round"
          strokeDasharray={circ}
          strokeDashoffset={offset}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="text-lg font-semibold text-white">{value}%</span>
        <span className="text-[10px] uppercase text-slate-500">{label}</span>
      </div>
    </div>
  );
}

function StorageRow({
  icon: Icon,
  label,
  value,
  tone,
}: {
  icon: typeof HardDrive;
  label: string;
  value: string;
  tone: 'info' | 'online' | 'idle';
}) {
  const color =
    tone === 'online' ? 'text-status-online' : tone === 'info' ? 'text-status-info' : 'text-slate-400';
  return (
    <div className="flex items-center justify-between">
      <span className="flex items-center gap-2 text-slate-400">
        <Icon size={14} className={color} />
        {label}
      </span>
      <span className="font-medium text-slate-200">{value}</span>
    </div>
  );
}
