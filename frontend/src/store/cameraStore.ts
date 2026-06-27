import { create } from 'zustand';

import type { Camera, CameraStatus } from '@/types';

interface CameraFilters {
  search: string;
  status: CameraStatus | 'all';
  zone: string | 'all';
  aiOnly: boolean;
}

interface CameraState {
  cameras: Camera[];
  selectedId: string | null;
  filters: CameraFilters;
  /** True while a mutation (create/update) is in-flight. */
  mutating: boolean;

  setCameras: (cameras: Camera[]) => void;
  upsert: (camera: Camera) => void;
  remove: (id: string) => void;
  setSelected: (id: string | null) => void;
  setFilters: (partial: Partial<CameraFilters>) => void;
  resetFilters: () => void;
  setMutating: (mutating: boolean) => void;
  /** Apply a status patch from the realtime socket. */
  patchStatus: (cameraId: string, status: CameraStatus) => void;
}

const defaultFilters: CameraFilters = {
  search: '',
  status: 'all',
  zone: 'all',
  aiOnly: false,
};

export const useCameraStore = create<CameraState>((set) => ({
  cameras: [],
  selectedId: null,
  filters: defaultFilters,
  mutating: false,

  setCameras: (cameras) => set({ cameras }),

  upsert: (camera) =>
    set((state) => {
      const exists = state.cameras.some((c) => c.id === camera.id);
      const cameras = exists
        ? state.cameras.map((c) => (c.id === camera.id ? camera : c))
        : [...state.cameras, camera];
      return { cameras };
    }),

  remove: (id) =>
    set((state) => ({
      cameras: state.cameras.filter((c) => c.id !== id),
      selectedId: state.selectedId === id ? null : state.selectedId,
    })),

  setSelected: (selectedId) => set({ selectedId }),

  setFilters: (partial) =>
    set((state) => ({ filters: { ...state.filters, ...partial } })),

  resetFilters: () => set({ filters: defaultFilters }),

  setMutating: (mutating) => set({ mutating }),

  patchStatus: (cameraId, status) =>
    set((state) => ({
      cameras: state.cameras.map((c) =>
        c.id === cameraId ? { ...c, status, lastSeenAt: new Date().toISOString() } : c,
      ),
    })),
}));
