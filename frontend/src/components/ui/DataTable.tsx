import { useMemo, useState, type ReactNode } from 'react';
import {
  ChevronLeft,
  ChevronRight,
  ChevronDown,
  ChevronUp,
  ChevronsUpDown,
} from 'lucide-react';

import { cn } from '@/lib/utils';
import type { SortDirection } from '@/types';

export interface DataTableColumn<T> {
  key: string;
  header: ReactNode;
  /** Render a cell for the given row. */
  render: (row: T) => ReactNode;
  sortable?: boolean;
  /** Value used for sorting if different from render. */
  sortValue?: (row: T) => string | number;
  className?: string;
  headerClassName?: string;
  width?: string;
}

export interface DataTableProps<T> {
  columns: DataTableColumn<T>[];
  data: T[];
  rowKey: (row: T) => string;
  /** Loading skeleton state. */
  loading?: boolean;
  /** Empty state message. */
  emptyMessage?: string;
  // Pagination
  page?: number;
  pageSize?: number;
  total?: number;
  onPageChange?: (page: number) => void;
  // Sorting (controlled)
  sortKey?: string;
  sortDir?: SortDirection;
  onSort?: (key: string) => void;
  // Row interactions
  onRowClick?: (row: T) => void;
  className?: string;
}

export default function DataTable<T>({
  columns,
  data,
  rowKey,
  loading,
  emptyMessage = 'No records found.',
  page = 1,
  pageSize = 10,
  total,
  onPageChange,
  sortKey,
  sortDir,
  onSort,
  onRowClick,
  className,
}: DataTableProps<T>) {
  const computedTotal = total ?? data.length;
  const totalPages = Math.max(1, Math.ceil(computedTotal / pageSize));

  const SortIcon = ({ col }: { col: DataTableColumn<T> }) => {
    if (!col.sortable || !onSort) return null;
    const active = sortKey === col.key;
    return active ? (
      sortDir === 'asc' ? (
        <ChevronUp size={14} />
      ) : (
        <ChevronDown size={14} />
      )
    ) : (
      <ChevronsUpDown size={14} className="text-slate-600" />
    );
  };

  return (
    <div className={cn('flex flex-col', className)}>
      <div className="overflow-x-auto scrollbar-thin">
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="border-b border-white/[0.06] text-left">
              {columns.map((col) => (
                <th
                  key={col.key}
                  style={col.width ? { width: col.width } : undefined}
                  className={cn(
                    'px-4 py-3 text-xs font-medium uppercase tracking-wide text-slate-400',
                    col.sortable && onSort && 'cursor-pointer select-none',
                    col.headerClassName,
                  )}
                  onClick={() =>
                    col.sortable && onSort?.(col.key)
                  }
                >
                  <span className="inline-flex items-center gap-1">
                    {col.header}
                    <SortIcon col={col} />
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {loading ? (
              Array.from({ length: 5 }).map((_, i) => (
                <tr key={`skeleton-${i}`} className="border-b border-white/[0.04]">
                  {columns.map((col) => (
                    <td key={col.key} className="px-4 py-3">
                      <div className="h-4 w-full animate-pulse rounded bg-white/5" />
                    </td>
                  ))}
                </tr>
              ))
            ) : data.length === 0 ? (
              <tr>
                <td
                  colSpan={columns.length}
                  className="px-4 py-12 text-center text-sm text-slate-500"
                >
                  {emptyMessage}
                </td>
              </tr>
            ) : (
              data.map((row) => (
                <tr
                  key={rowKey(row)}
                  onClick={onRowClick ? () => onRowClick(row) : undefined}
                  className={cn(
                    'border-b border-white/[0.04] transition-colors',
                    onRowClick && 'cursor-pointer hover:bg-white/[0.03]',
                  )}
                >
                  {columns.map((col) => (
                    <td key={col.key} className={cn('px-4 py-3 align-middle', col.className)}>
                      {col.render(row)}
                    </td>
                  ))}
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      {onPageChange && (
        <DataTablePagination
          page={page}
          totalPages={totalPages}
          total={computedTotal}
          pageSize={pageSize}
          onPageChange={onPageChange}
        />
      )}
    </div>
  );
}

function DataTablePagination({
  page,
  totalPages,
  total,
  pageSize,
  onPageChange,
}: {
  page: number;
  totalPages: number;
  total: number;
  pageSize: number;
  onPageChange: (page: number) => void;
}) {
  const rangeStart = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const rangeEnd = Math.min(page * pageSize, total);

  return (
    <div className="flex items-center justify-between border-t border-white/[0.06] px-4 py-3 text-xs text-slate-400">
      <span>
        Showing <span className="text-slate-200">{rangeStart}</span>–
        <span className="text-slate-200">{rangeEnd}</span> of{' '}
        <span className="text-slate-200">{total}</span>
      </span>
      <div className="flex items-center gap-1">
        <button
          disabled={page <= 1}
          onClick={() => onPageChange(page - 1)}
          className="btn-focus inline-flex h-8 w-8 items-center justify-center rounded-md border border-white/10 text-slate-300 hover:bg-white/5 disabled:opacity-40"
        >
          <ChevronLeft size={16} />
        </button>
        <span className="px-2 text-slate-300">
          {page} / {totalPages}
        </span>
        <button
          disabled={page >= totalPages}
          onClick={() => onPageChange(page + 1)}
          className="btn-focus inline-flex h-8 w-8 items-center justify-center rounded-md border border-white/10 text-slate-300 hover:bg-white/5 disabled:opacity-40"
        >
          <ChevronRight size={16} />
        </button>
      </div>
    </div>
  );
}

/** Convenience: client-side sort helper for tables that don't use server sort. */
export function useClientSort<T>(data: T[], getSortValue?: (row: T) => string | number) {
  const [sortKey, setSortKey] = useState<string | null>(null);
  const [sortDir, setSortDir] = useState<SortDirection>('asc');

  const sorted = useMemo(() => {
    if (!sortKey) return data;
    const copy = [...data];
    copy.sort((a, b) => {
      const av = getSortValue ? getSortValue(a) : (a as Record<string, unknown>)[sortKey];
      const bv = getSortValue ? getSortValue(b) : (b as Record<string, unknown>)[sortKey];
      if (av === bv) return 0;
      const cmp = av > bv ? 1 : -1;
      return sortDir === 'asc' ? cmp : -cmp;
    });
    return copy;
  }, [data, sortKey, sortDir, getSortValue]);

  const onSort = (key: string) => {
    if (sortKey === key) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'));
    } else {
      setSortKey(key);
      setSortDir('asc');
    }
  };

  return { sorted, sortKey, sortDir, onSort };
}
