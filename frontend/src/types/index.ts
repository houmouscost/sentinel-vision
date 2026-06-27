/**
 * Core domain types for the Sentinel Vision surveillance platform.
 */

/* ----------------------------- Auth & Users ----------------------------- */

export type Role =
  | 'super_admin'
  | 'admin'
  | 'operator'
  | 'analyst'
  | 'auditor'
  | 'viewer';

export interface User {
  id: string;
  email: string;
  username: string;
  fullName: string;
  avatarUrl?: string;
  role: Role;
  status: 'active' | 'inactive' | 'suspended';
  lastLoginAt?: string;
  permissions: string[];
  createdAt: string;
  updatedAt: string;
}

export interface AuthTokens {
  accessToken: string;
  refreshToken: string;
  expiresIn: number;
}

export interface LoginCredentials {
  email: string;
  password: string;
  remember?: boolean;
}

/* ------------------------------ Cameras -------------------------------- */

export type CameraStatus = 'online' | 'offline' | 'warning' | 'error';
export type CameraType =
  | 'ip'
  | 'rtsp'
  | 'usb'
  | 'analog'
  | 'thermal'
  | 'panoramic'
  | 'ptz';

export interface Camera {
  id: string;
  name: string;
  location: string;
  description?: string;
  type: CameraType;
  status: CameraStatus;
  manufacturer?: string;
  model?: string;
  /** RTSP/HTTP stream URL */
  streamUrl: string;
  /** Username for camera auth */
  username?: string;
  /** Populated only when editing credentials */
  password?: string;
  resolution?: string;
  fps?: number;
  /** Whether AI detection is enabled for this camera */
  aiEnabled: boolean;
  recording: boolean;
  /** Recorded latency in ms */
  latencyMs?: number;
  tags: string[];
  group?: string;
  zone?: string;
  lastSeenAt?: string;
  createdAt: string;
  updatedAt: string;
}

/* ------------------------------ AI Detection --------------------------- */

export type DetectionClass =
  | 'person'
  | 'vehicle'
  | 'face'
  | 'weapon'
  | 'intrusion'
  | 'loitering'
  | 'crowd'
  | 'fire'
  | 'smoke'
  | 'animal'
  | 'object_left'
  | 'object_removed'
  | 'license_plate'
  | 'fall'
  | 'fight'
  | 'other';

export interface BoundingBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface AIDetection {
  id: string;
  cameraId: string;
  class: DetectionClass;
  label: string;
  confidence: number; // 0..1
  bbox: BoundingBox;
  /** Optional snapshot image URL */
  snapshotUrl?: string;
  /** Detected at (ISO string) */
  timestamp: string;
  model: string;
  metadata?: Record<string, unknown>;
}

/* ------------------------------- Events -------------------------------- */

export type EventType =
  | 'motion'
  | 'ai_detection'
  | 'camera_offline'
  | 'camera_online'
  | 'recording_started'
  | 'recording_stopped'
  | 'system'
  | 'alert';

export type EventSeverity = 'info' | 'low' | 'medium' | 'high' | 'critical';

export interface SurveillanceEvent {
  id: string;
  type: EventType;
  severity: EventSeverity;
  title: string;
  description?: string;
  cameraId?: string;
  cameraName?: string;
  detection?: AIDetection;
  thumbnailUrl?: string;
  acknowledged: boolean;
  acknowledgedBy?: string;
  metadata?: Record<string, unknown>;
  timestamp: string;
}

/* ----------------------------- Incidents ------------------------------- */

export type IncidentStatus =
  | 'open'
  | 'investigating'
  | 'in_review'
  | 'resolved'
  | 'closed'
  | 'false_positive';

export type IncidentSeverity = 'low' | 'medium' | 'high' | 'critical';

export interface Incident {
  id: string;
  reference: string;
  title: string;
  description: string;
  severity: IncidentSeverity;
  status: IncidentStatus;
  cameraIds: string[];
  eventIds: string[];
  assignedTo?: string;
  createdById: string;
  resolvedAt?: string;
  /** Free-form timeline entries */
  timeline: IncidentTimelineEntry[];
  tags: string[];
  createdAt: string;
  updatedAt: string;
}

export interface IncidentTimelineEntry {
  id: string;
  type: 'comment' | 'status_change' | 'assignment' | 'evidence';
  message: string;
  authorId: string;
  authorName: string;
  timestamp: string;
}

/* ---------------------------- Evidence --------------------------------- */

export type EvidenceType = 'video' | 'image' | 'snapshot' | 'document' | 'audio';
export type EvidenceStatus = 'pending' | 'processing' | 'ready' | 'failed';

export interface Evidence {
  id: string;
  incidentId?: string;
  cameraId?: string;
  name: string;
  type: EvidenceType;
  status: EvidenceStatus;
  sizeBytes: number;
  mimeType: string;
  url: string;
  thumbnailUrl?: string;
  sha256?: string;
  uploadedById: string;
  reviewed: boolean;
  metadata?: Record<string, unknown>;
  createdAt: string;
}

/* --------------------------- Notifications ----------------------------- */

export type NotificationType =
  | 'incident'
  | 'event'
  | 'system'
  | 'camera'
  | 'audit';

export interface AppNotification {
  id: string;
  type: NotificationType;
  title: string;
  message: string;
  read: boolean;
  level: EventSeverity;
  link?: string;
  timestamp: string;
}

/* --------------------------- Dashboard --------------------------------- */

export interface DashboardStats {
  activeCameras: number;
  totalCameras: number;
  offlineCameras: number;
  todayDetections: number;
  openIncidents: number;
  criticalIncidents: number;
  storageUsedGb: number;
  storageTotalGb: number;
  systemHealth: number; // 0..100
  uptimePercent: number;
  /** Detections bucketed by hour for trend chart */
  detectionTrend: TimeSeriesPoint[];
  /** Events bucketed by class for distribution */
  detectionByClass: { label: string; value: number }[];
  /** Recent activity items */
  recentActivity: SurveillanceEvent[];
}

export interface TimeSeriesPoint {
  timestamp: string;
  value: number;
  label?: string;
}

/* ------------------------------ Shared --------------------------------- */

export interface Paginated<T> {
  items: T[];
  total: number;
  page: number;
  pageSize: number;
  totalPages: number;
}

export interface ApiError {
  statusCode: number;
  message: string;
  code?: string;
  details?: Record<string, unknown>;
}

export interface DateRange {
  start: string;
  end: string;
}

export type SortDirection = 'asc' | 'desc';

export interface SortConfig<T = string> {
  key: T;
  direction: SortDirection;
}

export interface FilterParams {
  page?: number;
  pageSize?: number;
  sortBy?: string;
  sortDir?: SortDirection;
  search?: string;
  [key: string]: unknown;
}
