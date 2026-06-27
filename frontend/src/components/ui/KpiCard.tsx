import type { LucideIcon } from 'lucide-react';
import { ArrowDownRight, ArrowUpRight, Minus } from 'lucide-react';

import Card from '@/components/ui/Card';
import { cn } from '@/lib/utils';

export interface KpiCardProps {
  label: string;
  value: string | number;
  /** Optional secondary metric shown beneath the value. */
  hint?: string;
  icon?: LucideIcon;
  iconClassName?: string;
  /** Percentage delta vs. previous period. Positive = green, negative = red. */
  trend?: number;
  /** Caption appended to the trend (e.g. "vs last week"). */
  trendCaption?: string;
  className?: string;
}

export default function KpiCard({
  label,
  value,
  hint,
  icon: Icon,
  iconClassName,
  trend,
  trendCaption,
  className,
}: KpiCardProps) {
  const trendUp = typeof trend === 'number' && trend > 0;
  const trendDown = typeof trend === 'number' && trend < 0;
  const TrendIcon = trendUp ? ArrowUpRight : trendDown ? ArrowDownRight : Minus;

  return (
    <Card className={cn('relative overflow-hidden', className)}>
      <div className="flex items-start justify-between">
        <div className="min-w-0">
          <p className="text-xs font-medium uppercase tracking-wide text-slate-400">
            {label}
          </p>
          <p className="mt-2 text-2xl font-semibold text-white">{value}</p>
          {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
        </div>
        {Icon && (
          <span
            className={cn(
              'flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-brand-500/10 text-brand-400',
              iconClassName,
            )}
          >
            <Icon size={18} />
          </span>
        )}
      </div>

      {typeof trend === 'number' && (
        <div className="mt-3 flex items-center gap-1.5 text-xs">
          <span
            className={cn(
              'inline-flex items-center gap-0.5 font-medium',
              trendUp && 'text-status-online',
              trendDown && 'text-status-offline',
              !trendUp && !trendDown && 'text-slate-400',
            )}
          >
            <TrendIcon size={14} />
            {Math.abs(trend)}%
          </span>
          {trendCaption && (
            <span className="text-slate-500">{trendCaption}</span>
          )}
        </div>
      )}
    </Card>
  );
}
