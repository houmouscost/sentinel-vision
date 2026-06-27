import { useQuery } from '@tanstack/react-query';

import { http } from '@/lib/api';
import type { FilterParams, Paginated, SurveillanceEvent } from '@/types';

export const eventKeys = {
  all: ['events'] as const,
  list: (filters?: FilterParams) => ['events', 'list', filters ?? {}] as const,
  detail: (id: string) => ['events', 'detail', id] as const,
};

export interface EventFilters extends FilterParams {
  type?: string;
  severity?: string;
  cameraId?: string;
  acknowledged?: boolean;
  from?: string;
  to?: string;
}

/**
 * Paginated, filterable event log.
 */
export function useEvents(filters: EventFilters = {}) {
  return useQuery({
    queryKey: eventKeys.list(filters),
    queryFn: () =>
      http.get<Paginated<SurveillanceEvent>>('/events', { params: filters }),
    placeholderData: (prev) => prev,
    // Events change often — keep them fresh.
    refetchInterval: 30_000,
  });
}

/** Fetch a single event (used by the detail drawer). */
export function useEvent(id: string | undefined) {
  return useQuery({
    queryKey: eventKeys.detail(id ?? ''),
    queryFn: () => http.get<SurveillanceEvent>(`/events/${id}`),
    enabled: Boolean(id),
  });
}

/** Acknowledge / un-acknowledge an event. */
export function useAcknowledgeEvent() {
  // Returned via useMutation in the consuming component to keep this file
  // side-effect free for React Query cache invalidation patterns.
  return {
    ack: (id: string) =>
      http.post<SurveillanceEvent>(`/events/${id}/acknowledge`),
    unack: (id: string) =>
      http.post<SurveillanceEvent>(`/events/${id}/unacknowledge`),
  };
}
