import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';

import { http } from '@/lib/api';
import { useCameraStore } from '@/store/cameraStore';
import type { Camera, FilterParams, Paginated } from '@/types';

export const cameraKeys = {
  all: ['cameras'] as const,
  list: (filters?: FilterParams) => ['cameras', 'list', filters ?? {}] as const,
  detail: (id: string) => ['cameras', 'detail', id] as const,
};

export function useCameras(filters: FilterParams = {}) {
  const { setCameras } = useCameraStore();

  return useQuery({
    queryKey: cameraKeys.list(filters),
    queryFn: async () => {
      const res = await http.get<Paginated<Camera>>('/cameras', { params: filters });
      setCameras(res.items);
      return res;
    },
    placeholderData: (prev) => prev,
  });
}

export function useCamera(id: string | undefined) {
  return useQuery({
    queryKey: cameraKeys.detail(id ?? ''),
    queryFn: () => http.get<Camera>(`/cameras/${id}`),
    enabled: Boolean(id),
  });
}

type CameraInput = Omit<
  Camera,
  'id' | 'createdAt' | 'updatedAt' | 'status' | 'lastSeenAt'
> &
  Partial<Pick<Camera, 'id' | 'status' | 'lastSeenAt'>>;

export function useUpsertCamera() {
  const qc = useQueryClient();
  const { upsert } = useCameraStore();

  return useMutation({
    mutationFn: async (input: CameraInput) => {
      if (input.id) {
        return http.put<Camera>(`/cameras/${input.id}`, input);
      }
      return http.post<Camera>('/cameras', input);
    },
    onSuccess: (camera) => {
      upsert(camera);
      qc.invalidateQueries({ queryKey: cameraKeys.all });
    },
  });
}

export function useDeleteCamera() {
  const qc = useQueryClient();
  const { remove } = useCameraStore();

  return useMutation({
    mutationFn: (id: string) => http.delete<void>(`/cameras/${id}`),
    onSuccess: (_, id) => {
      remove(id);
      qc.invalidateQueries({ queryKey: cameraKeys.all });
    },
  });
}

/** Trigger a backend connectivity probe against the given RTSP/HTTP config. */
export function useTestCameraConnection() {
  return useMutation({
    mutationFn: (payload: {
      streamUrl: string;
      username?: string;
      password?: string;
    }) => http.post<{ ok: boolean; latencyMs: number; message?: string }>(
      '/cameras/test-connection',
      payload,
    ),
  });
}
