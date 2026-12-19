export type Category = {
  id: number;
  name: string;
};

export type InventoryAvailability = 'available' | 'reserved' | 'sold';
export type SortingStatus = 'success' | 'needs_review' | 'failed';

export type InventoryItem = {
  item_id: string;
  category: string;
  ai_confidence: number;
  sorting_status: SortingStatus;
  item_timestamp: string;
  availability: InventoryAvailability;
  created_at: string;
  updated_at: string;
};

export type SortingEvent = {
  item_id: string;
  category: string;
  ai_confidence: number;
  sorting_status: SortingStatus;
  timestamp: string;
};

export type Order = {
  order_id: string;
  item_id: string;
  status: 'placed' | 'fulfilled' | 'cancelled';
  created_at: string;
};

export type Prediction = {
  category: string;
  candidate_category: string;
  confidence: number;
  confidence_threshold: number;
  accepted: boolean;
  needs_review: boolean;
  confidence_scores: Record<string, number>;
};

export type EdgeAgentStatus = {
  machine: { status: string; mode: string; motion_enabled: boolean };
  camera: { status: string; connected: boolean; url: string; error: string | null; frame_age_seconds: number | null };
  ai: {
    status: string;
    available: boolean;
    model_path: string;
    error: string | null;
    confidence_threshold: number | null;
    prediction: Prediction | null;
    prediction_age_seconds: number | null;
    prediction_needs_review: boolean;
  };
  esp32: {
    status: string;
    mode: string;
    connected: boolean;
    port: string | null;
    error: string | null;
    sensors: Record<string, boolean | null>;
    controller_status: Record<string, unknown> | null;
  };
  backend: { url: string };
};

const backendBase = (import.meta.env.VITE_BACKEND_BASE_URL || '/api').replace(/\/$/, '');
const edgeBase = (import.meta.env.VITE_EDGE_AGENT_BASE_URL?.trim() || (import.meta.env.DEV ? '/edge-agent' : '')).replace(/\/$/, '');
export const edgeAgentConfigured = Boolean(edgeBase);

function edgeUrl(path: string): string {
  if (!edgeBase) throw new Error('Local Edge Agent not connected');
  return `${edgeBase}${path}`;
}

export class ApiError extends Error {
  constructor(message: string, public status: number) {
    super(message);
  }
}

async function requestJson<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    ...init,
    headers: {
      Accept: 'application/json',
      ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
      ...init?.headers,
    },
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) {
    const detail = payload && typeof payload.detail === 'string' ? payload.detail : `Request failed (${response.status})`;
    throw new ApiError(detail, response.status);
  }
  return payload as T;
}

async function getPages<T>(path: string): Promise<T[]> {
  const pageSize = 100;
  const rows: T[] = [];
  for (let offset = 0; ; offset += pageSize) {
    const separator = path.includes('?') ? '&' : '?';
    const page = await requestJson<T[]>(`${backendBase}${path}${separator}limit=${pageSize}&offset=${offset}`);
    rows.push(...page);
    if (page.length < pageSize) return rows;
  }
}

export const api = {
  health: () => requestJson<{ status: string; database: string }>(`${backendBase}/health`),
  categories: () => requestJson<Category[]>(`${backendBase}/categories`),
  inventory: () => getPages<InventoryItem>('/inventory'),
  availableInventory: () => getPages<InventoryItem>('/inventory?availability=available'),
  inventoryItem: (itemId: string) => requestJson<InventoryItem>(`${backendBase}/inventory/${encodeURIComponent(itemId)}`),
  updateInventory: (itemId: string, availability: InventoryAvailability) => requestJson<InventoryItem>(`${backendBase}/inventory/${encodeURIComponent(itemId)}`, {
    method: 'PATCH', body: JSON.stringify({ availability }),
  }),
  sortingEvents: () => getPages<SortingEvent>('/sorting-events'),
  orders: () => getPages<Order>('/orders'),
  placeOrder: (itemId: string) => requestJson<Order>(`${backendBase}/orders`, {
    method: 'POST', body: JSON.stringify({ item_id: itemId }),
  }),
  edgeStatus: () => requestJson<EdgeAgentStatus>(edgeUrl('/api/status')),
  edgeHealth: () => requestJson<{ status: string; scope: string }>(edgeUrl('/api/health')),
  edgeVideoUrl: edgeBase ? edgeUrl('/api/video') : undefined,
};
