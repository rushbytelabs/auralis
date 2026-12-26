import type {
  CatalogVoice,
  Generation,
  LibraryResponse,
  PreviewPayload,
  Settings,
  TemplatesResponse,
} from './types';

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function errorMessage(response: Response): Promise<string> {
  try {
    const data = await response.json();
    if (typeof data?.detail === 'string') return data.detail;
    if (Array.isArray(data?.detail) && data.detail[0]?.msg) return String(data.detail[0].msg);
    if (typeof data?.message === 'string') return data.message;
  } catch {
    // Response wasn't JSON; fall through.
  }
  if (response.status === 502 || response.status === 503) {
    return 'The neural voice service is busy right now. Please try again in a moment.';
  }
  return `Request failed (${response.status}). Please try again.`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch {
    throw new ApiError("Can't reach the Auralis engine. Make sure the backend is running, then try again.", 0);
  }
  if (!response.ok) {
    throw new ApiError(await errorMessage(response), response.status);
  }
  return (await response.json()) as T;
}

function jsonInit(body: unknown): RequestInit {
  return {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  };
}

export const api = {
  templates(): Promise<TemplatesResponse> {
    return request<TemplatesResponse>('/api/templates');
  },

  library(): Promise<LibraryResponse> {
    return request<LibraryResponse>('/api/library');
  },

  async catalog(): Promise<CatalogVoice[]> {
    const data = await request<{ voices: CatalogVoice[]; count: number }>('/api/catalog');
    return data.voices;
  },

  generate(payload: {
    text: string;
    title: string;
    voice: Record<string, unknown>;
    settings: Settings;
  }): Promise<Generation> {
    return request<Generation>('/api/generate', jsonInit(payload));
  },

  async preview(payload: PreviewPayload): Promise<Blob> {
    let response: Response;
    try {
      response = await fetch('/api/preview', jsonInit(payload));
    } catch {
      throw new ApiError("Can't reach the Auralis engine for previews.", 0);
    }
    if (!response.ok) {
      throw new ApiError(await errorMessage(response), response.status);
    }
    return response.blob();
  },

  deleteGeneration(id: string): Promise<{ deleted: boolean; id: string }> {
    return request<{ deleted: boolean; id: string }>(`/api/library/${id}`, { method: 'DELETE' });
  },
};
