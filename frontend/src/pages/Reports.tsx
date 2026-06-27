import { useState } from 'react';
import { Download, Calendar, FileDown } from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';

import Button from '@/components/ui/Button';
import Card, { CardHeader } from '@/components/ui/Card';
import KpiCard from '@/components/ui/KpiCard';

const TREND_7D = [
  { day: 'Mon', detections: 1820, incidents: 4 },
  { day: 'Tue', detections: 2104, incidents: 6 },
  { day: 'Wed', detections: 1980, incidents: 3 },
  { day: 'Thu', detections: 2450, incidents: 8 },
  { day: 'Fri', detections: 2754, incidents: 7 },
  { day: 'Sat', detections: 1320, incidents: 2 },
  { day: 'Sun', detections: 980, incidents: 1 },
];

const BY_ZONE = [
  { zone: 'Zone A', value: 4120 },
  { zone: 'Zone B', value: 2890 },
  { zone: 'Zone C', value: 1740 },
  { zone: 'Zone D', value: 980 },
];

const RANGES = [
  { key: '24h', label: '24 hours' },
  { key: '7d', label: '7 days' },
  { key: '30d', label: '30 days' },
  { key: '90d', label: '90 days' },
];

export default function Reports() {
  const [range, setRange] = useState('7d');

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">Reports &amp; Analytics</h1>
          <p className="text-sm text-slate-400">Visualise trends and export audit data.</p>
        </div>
        <div className="flex items-center gap-2">
          {/* Date range picker */}
          <div className="flex items-center rounded-lg border border-white/10 px-2 py-1 text-sm text-slate-300">
            <Calendar size={14} className="text-slate-500" />
            <select
              value={range}
              onChange={(e) => setRange(e.target.value)}
              className="bg-transparent px-1.5 outline-none"
            >
              {RANGES.map((r) => (
                <option key={r.key} value={r.key} className="bg-surface-raised">
                  {r.label}
                </option>
              ))}
            </select>
          </div>
          <Button variant="outline" size="sm">
            <FileDown size={14} /> Export CSV
          </Button>
          <Button variant="outline" size="sm">
            <Download size={14} /> Export PDF
          </Button>
        </div>
      </div>

      {/* KPI summary */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard label="Total Detections" value="13,504" trend={8.2} trendCaption="vs prior period" />
        <KpiCard label="Incidents Opened" value="31" trend={-4.1} trendCaption="vs prior period" />
        <KpiCard label="Avg Response" value="14m" trend={-12} trendCaption="faster" />
        <KpiCard label="False Positive Rate" value="3.2%" trend={-0.8} trendCaption="improved" />
      </div>

      {/* Trend chart */}
      <Card>
        <CardHeader title="Detection & Incident Trend" subtitle={`Last ${range}`} />
        <div className="mt-4 h-80">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart data={TREND_7D} margin={{ top: 4, right: 8, left: -16, bottom: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.08)" />
              <XAxis dataKey="day" tick={{ fill: '#64748b', fontSize: 11 }} tickLine={false} axisLine={false} />
              <YAxis tick={{ fill: '#64748b', fontSize: 11 }} tickLine={false} axisLine={false} />
              <Tooltip
                contentStyle={{
                  background: '#111620',
                  border: '1px solid rgba(255,255,255,0.1)',
                  borderRadius: 8,
                  fontSize: 12,
                }}
              />
              <Line type="monotone" dataKey="detections" stroke="#3366ff" strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="incidents" stroke="#f59e0b" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      </Card>

      {/* Zone breakdown */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader title="Detections by Zone" />
          <div className="mt-4 h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={BY_ZONE} layout="vertical" margin={{ top: 4, right: 16, left: 8, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="rgba(148,163,184,0.08)" horizontal={false} />
                <XAxis type="number" tick={{ fill: '#64748b', fontSize: 11 }} tickLine={false} axisLine={false} />
                <YAxis dataKey="zone" type="category" tick={{ fill: '#64748b', fontSize: 11 }} tickLine={false} axisLine={false} width={56} />
                <Tooltip
                  cursor={{ fill: 'rgba(255,255,255,0.03)' }}
                  contentStyle={{ background: '#111620', border: '1px solid rgba(255,255,255,0.1)', borderRadius: 8, fontSize: 12 }}
                />
                <Bar dataKey="value" fill="#3366ff" radius={[0, 4, 4, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card>
          <CardHeader title="Report Templates" subtitle="Generate & schedule" />
          <div className="mt-4 space-y-2">
            {[
              { name: 'Daily Activity Summary', desc: 'Detections, incidents, camera uptime' },
              { name: 'Weekly Incident Review', desc: 'All incidents with resolution status' },
              { name: 'Monthly Compliance Audit', desc: 'Chain-of-custody + access logs' },
              { name: 'Camera Health Report', desc: 'Latency, uptime, offline events' },
            ].map((r) => (
              <div
                key={r.name}
                className="flex items-center justify-between rounded-lg border border-white/[0.06] px-3 py-2.5 hover:bg-white/[0.03]"
              >
                <div>
                  <p className="text-sm font-medium text-slate-200">{r.name}</p>
                  <p className="text-xs text-slate-500">{r.desc}</p>
                </div>
                <Button size="sm" variant="ghost">
                  Generate
                </Button>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
