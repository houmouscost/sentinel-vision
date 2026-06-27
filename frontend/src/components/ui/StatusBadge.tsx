import { cn } from '@/lib/utils';
import type { CameraStatus, EventSeverity } from '@/types';

type BadgeTone = 'online' | 'offline' | 'warning' | 'error' | 'info' | 'idle';

export interface StatusBadgeProps {
  tone?: BadgeTone;
  status?: CameraStatus | EventSeverity;
  label?: string;
  /** Show a pulsing dot indicator. */
  dot?: boolean;
  className?: string;
}

/** Map raw status strings to a tone. */
const statusToTone: Record<string, BadgeTone> = {
  online: 'online',
  active: 'online',
  resolved: 'online',
  success: 'online',
  offline: 'offline',
  error: 'offline',
  closed: 'offline',
  failed: 'offline',
  warning: 'warning',
  investigating: 'warning',
  medium: 'warning',
  in_review: 'warning',
  pending: 'warning',
  processing: 'warning',
  critical: 'error',
  high: 'error',
  info: 'info',
  low: 'info',
  open: 'info',
  idle: 'idle',
};

const toneClasses: Record<BadgeTone, { wrap: string; dot: string; label: string }> = {
  online: {
    wrap: 'bg-status-online/10 text-status-online border-status-online/20',
    dot: 'bg-status-online',
    label: 'text-status-online',
  },
  offline: {
    wrap: 'bg-status-offline/10 text-status-offline border-status-offline/20',
    dot: 'bg-status-offline',
    label: 'text-status-offline',
  },
  warning: {
    wrap: 'bg-status-warning/10 text-status-warning border-status-warning/20',
    dot: 'bg-status-warning',
    label: 'text-status-warning',
  },
  error: {
    wrap: 'bg-danger/10 text-danger border-danger/20',
    dot: 'bg-danger',
    label: 'text-danger',
  },
  info: {
    wrap: 'bg-status-info/10 text-status-info border-status-info/20',
    dot: 'bg-status-info',
    label: 'text-status-info',
  },
  idle: {
    wrap: 'bg-slate-500/10 text-slate-400 border-slate-500/20',
    dot: 'bg-slate-500',
    label: 'text-slate-400',
  },
};

export default function StatusBadge({
  tone,
  status,
  label,
  dot = true,
  className,
}: StatusBadgeProps) {
  const resolvedTone: BadgeTone =
    tone ?? (status ? (statusToTone[status] ?? 'idle') : 'idle');
  const classes = toneClasses[resolvedTone];
  const text = label ?? (status ? prettify(status) : resolvedTone);

  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium capitalize',
        classes.wrap,
        className,
      )}
    >
      {dot && (
        <span
          className={cn(
            'h-1.5 w-1.5 rounded-full',
            classes.dot,
            resolvedTone === 'online' && 'animate-pulse',
          )}
        />
      )}
      <span className={classes.label}>{text}</span>
    </span>
  );
}

function prettify(value: string): string {
  return value.replace(/_/g, ' ');
}
