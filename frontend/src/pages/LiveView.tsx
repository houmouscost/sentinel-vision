import { useState } from 'react';
import {
  Grid2x2,
  Grid3x3,
  Maximize2,
  Video,
  Sparkles,
  Volume2,
  Settings2,
} from 'lucide-react';

import Button from '@/components/ui/Button';
import StatusBadge from '@/components/ui/StatusBadge';
import { cn } from '@/lib/utils';

interface FeedTile {
  id: string;
  name: string;
  location: string;
  status: 'online' | 'offline' | 'warning';
  recording: boolean;
}

const FEEDS: FeedTile[] = [
  { id: '1', name: 'Front Entrance', location: 'Building A', status: 'online', recording: true },
  { id: '2', name: 'Loading Bay', location: 'Warehouse', status: 'warning', recording: true },
  { id: '3', name: 'Parking Lot', location: 'Exterior', status: 'online', recording: true },
  { id: '4', name: 'Server Room', location: 'Building B', status: 'online', recording: true },
  { id: '5', name: 'Lobby', location: 'Building A', status: 'online', recording: false },
  { id: '6', name: 'Roof Access', location: 'Rooftop', status: 'offline', recording: false },
  { id: '7', name: 'Emergency Exit', location: 'Building B', status: 'online', recording: true },
  { id: '8', name: 'Reception', location: 'Building A', status: 'online', recording: true },
  { id: '9', name: 'Corridor L2', location: 'Building B', status: 'online', recording: false },
];

export default function LiveView() {
  const [layout, setLayout] = useState<2 | 3>(3);
  const [aiOverlay, setAiOverlay] = useState(true);
  const [fullscreenId, setFullscreenId] = useState<string | null>(null);
  const [selected, setSelected] = useState<FeedTile[]>(FEEDS);

  const cols = layout === 2 ? 'grid-cols-1 sm:grid-cols-2' : 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-3';

  const fullscreenFeed = fullscreenId ? FEEDS.find((f) => f.id === fullscreenId) : null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold text-white">Live View</h1>
          <p className="text-sm text-slate-400">
            Monitor camera feeds in real time with AI overlays.
          </p>
        </div>

        <div className="flex items-center gap-2">
          {/* Layout toggle */}
          <div className="flex rounded-lg border border-white/10 p-0.5">
            <button
              onClick={() => setLayout(2)}
              className={cn(
                'btn-focus flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs',
                layout === 2 ? 'bg-white/10 text-white' : 'text-slate-400 hover:text-white',
              )}
            >
              <Grid2x2 size={14} /> 2×2
            </button>
            <button
              onClick={() => setLayout(3)}
              className={cn(
                'btn-focus flex items-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs',
                layout === 3 ? 'bg-white/10 text-white' : 'text-slate-400 hover:text-white',
              )}
            >
              <Grid3x3 size={14} /> 3×3
            </button>
          </div>

          <Button
            variant={aiOverlay ? 'primary' : 'outline'}
            size="sm"
            onClick={() => setAiOverlay((s) => !s)}
          >
            <Sparkles size={14} /> AI Overlay
          </Button>
        </div>
      </div>

      {/* Grid */}
      <div className={cn('grid gap-3', cols)}>
        {selected.slice(0, layout * layout).map((feed) => (
          <FeedCard
            key={feed.id}
            feed={feed}
            aiOverlay={aiOverlay}
            onFullscreen={() => setFullscreenId(feed.id)}
          />
        ))}
      </div>

      {/* Fullscreen overlay */}
      {fullscreenFeed && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/90 p-6"
          onClick={() => setFullscreenId(null)}
        >
          <div className="relative aspect-video w-full max-w-6xl">
            <div className="absolute inset-0 flex items-center justify-center rounded-xl bg-surface-raised">
              <Video size={48} className="text-slate-700" />
              {aiOverlay && <OverlayDetections />}
            </div>
            <div className="absolute left-4 top-4 flex items-center gap-3">
              <span className="text-sm font-semibold text-white">{fullscreenFeed.name}</span>
              <StatusBadge status={fullscreenFeed.status} />
              {fullscreenFeed.recording && (
                <span className="inline-flex items-center gap-1.5 text-xs text-status-offline">
                  <span className="rec-dot" /> REC
                </span>
              )}
            </div>
            <button
              onClick={(e) => {
                e.stopPropagation();
                setFullscreenId(null);
              }}
              className="btn-focus absolute right-4 top-4 rounded-md bg-white/10 p-2 text-white hover:bg-white/20"
            >
              <Maximize2 size={16} />
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function FeedCard({
  feed,
  aiOverlay,
  onFullscreen,
}: {
  feed: FeedTile;
  aiOverlay: boolean;
  onFullscreen: () => void;
}) {
  return (
    <div className="group relative aspect-video overflow-hidden rounded-xl border border-white/[0.06] bg-black/60">
      <div className="absolute inset-0 flex items-center justify-center">
        <Video size={28} className="text-slate-700" />
      </div>

      {aiOverlay && feed.status === 'online' && <OverlayDetections />}

      {/* Top overlay */}
      <div className="absolute inset-x-0 top-0 flex items-center justify-between bg-gradient-to-b from-black/70 to-transparent px-3 py-2">
        <div className="flex items-center gap-2">
          <StatusBadge status={feed.status} dot />
          <span className="text-xs font-medium text-white">{feed.name}</span>
        </div>
        {feed.recording && (
          <span className="inline-flex items-center gap-1.5 text-[10px] font-medium text-status-offline">
            <span className="rec-dot" /> REC
          </span>
        )}
      </div>

      {/* Bottom controls */}
      <div className="absolute inset-x-0 bottom-0 flex items-center gap-1 bg-gradient-to-t from-black/70 to-transparent px-2 py-1.5 opacity-0 transition-opacity group-hover:opacity-100">
        <CtrlButton icon={Volume2} label="Audio" />
        <CtrlButton icon={Settings2} label="Settings" />
        <button
          onClick={onFullscreen}
          className="btn-focus ml-auto rounded p-1 text-slate-300 hover:bg-white/10 hover:text-white"
          aria-label="Fullscreen"
        >
          <Maximize2 size={15} />
        </button>
      </div>

      <span className="absolute left-3 bottom-3 text-[10px] text-slate-500 opacity-0 transition-opacity group-hover:opacity-100">
        {feed.location}
      </span>
    </div>
  );
}

function OverlayDetections() {
  return (
    <>
      <BoundingBox x={18} y={22} w={14} h={42} label="person · 0.96" tone="online" />
      <BoundingBox x={52} y={30} w={20} h={30} label="vehicle · 0.88" tone="info" />
    </>
  );
}

function BoundingBox({
  x,
  y,
  w,
  h,
  label,
  tone,
}: {
  x: number;
  y: number;
  w: number;
  h: number;
  label: string;
  tone: 'online' | 'info' | 'warning';
}) {
  const color =
    tone === 'online' ? 'border-status-online' : tone === 'info' ? 'border-status-info' : 'border-status-warning';
  const badge = tone === 'online' ? 'bg-status-online' : tone === 'info' ? 'bg-status-info' : 'bg-status-warning';
  return (
    <div
      className={cn('absolute rounded-sm border-2', color)}
      style={{ left: `${x}%`, top: `${y}%`, width: `${w}%`, height: `${h}%` }}
    >
      <span
        className={cn(
          'absolute -top-5 left-0 whitespace-nowrap rounded px-1 py-0.5 text-[9px] font-medium text-black',
          badge,
        )}
      >
        {label}
      </span>
    </div>
  );
}

function CtrlButton({ icon: Icon, label }: { icon: typeof Volume2; label: string }) {
  return (
    <button
      aria-label={label}
      className="btn-focus rounded p-1 text-slate-300 hover:bg-white/10 hover:text-white"
    >
      <Icon size={15} />
    </button>
  );
}
