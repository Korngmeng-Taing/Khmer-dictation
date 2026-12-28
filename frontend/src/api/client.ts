import type {
  DashboardResponse,
  DictationSubmitResponse,
  ExerciseListResponse,
  ExercisePublic,
  HandwritingRecognizeResponse,
  HistoryListResponse,
  SessionInfo,
  TTSModelOption,
  AdminExercise,
  AdminAudioDiagnostics,
} from "../types/api";

const API_BASE = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export function buildApiUrl(path: string): string {
  if (path.startsWith("http://") || path.startsWith("https://")) {
    return path;
  }
  return `${API_BASE}${path}`;
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(buildApiUrl(path), {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers ?? {}),
      },
    });
  } catch {
    throw new ApiError(
      "Network error: unable to reach the KhmerDictation server.",
      0
    );
  }

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const errBody = await response.json();
      if (typeof errBody?.detail === "string") {
        detail = errBody.detail;
      } else if (Array.isArray(errBody?.detail)) {
        detail = errBody.detail
          .map((item: { loc?: unknown[]; msg?: string }) => {
            const location = Array.isArray(item.loc) ? item.loc.join(".") : "request";
            return `${location}: ${item.msg ?? "invalid value"}`;
          })
          .join("; ");
      }
    } catch {
      // ignore non-JSON error bodies
    }
    throw new ApiError(detail, response.status);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  const contentType = response.headers.get("content-type") ?? "";
  if (contentType.includes("application/json")) {
    return (await response.json()) as T;
  }

  // Some fetch implementations (and lightweight test doubles) omit the
  // content-type header even when the successful response contains JSON.
  // Parse a non-empty body instead of silently returning undefined; this also
  // keeps the client tolerant of APIs that do not set the header correctly.
  const body = await response.text();
  if (!body.trim()) {
    return undefined as T;
  }
  try {
    return JSON.parse(body) as T;
  } catch {
    return undefined as T;
  }
}

async function requestBlob(path: string, init?: RequestInit): Promise<Blob> {
  let response: Response;
  try {
    response = await fetch(buildApiUrl(path), {
      ...init,
      cache: "no-store",
    });
  } catch {
    throw new ApiError(
      "Network error: unable to reach the KhmerDictation server.",
      0
    );
  }
  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const errBody = await response.json();
      if (typeof errBody?.detail === "string") detail = errBody.detail;
    } catch {
      // ignore non-JSON error bodies
    }
    throw new ApiError(detail, response.status);
  }
  return response.blob();
}

export const apiClient = {
  adminListExercises(token: string): Promise<AdminExercise[]> {
    return requestJson<AdminExercise[]>("/api/admin/exercises", {
      headers: { Authorization: `Bearer ${token}` },
    });
  },

  adminGetExercise(token: string, exerciseId: string): Promise<AdminExercise> {
    return requestJson<AdminExercise>(
      `/api/admin/exercises/${encodeURIComponent(exerciseId)}`,
      { headers: { Authorization: `Bearer ${token}` } }
    );
  },

  getTtsModels(): Promise<TTSModelOption[]> {
    return requestJson<TTSModelOption[]>("/api/tts-models");
  },

  adminGetAudio(token: string, exerciseId: string, model?: string): Promise<Blob> {
    const query = model ? `?model=${encodeURIComponent(model)}` : "";
    return requestBlob(
      `/api/admin/exercises/${encodeURIComponent(exerciseId)}/audio${query}`,
      { headers: { Authorization: `Bearer ${token}` } }
    );
  },

  adminGetAudioDiagnostics(
    token: string,
    exerciseId: string,
    model?: string
  ): Promise<AdminAudioDiagnostics> {
    const query = model ? `?model=${encodeURIComponent(model)}` : "";
    return requestJson<AdminAudioDiagnostics>(
      `/api/admin/exercises/${encodeURIComponent(exerciseId)}/audio/diagnostics${query}`,
      { headers: { Authorization: `Bearer ${token}` } }
    );
  },

  adminCreateExercise(token: string, payload: {
    exercise_type: "vocabulary" | "sentence";
    reference_text: string;
    meaning?: string;
    difficulty: string;
    topic?: string;
  }): Promise<AdminExercise> {
    return requestJson<AdminExercise>("/api/admin/exercises", {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      body: JSON.stringify(payload),
    });
  },

  adminUpdateExercise(token: string, exerciseId: string, payload: {
    exercise_type: "vocabulary" | "sentence";
    reference_text: string;
    meaning?: string;
    difficulty: string;
    topic?: string;
  }): Promise<AdminExercise> {
    return requestJson<AdminExercise>(`/api/admin/exercises/${encodeURIComponent(exerciseId)}`, {
      method: "PATCH",
      headers: { Authorization: `Bearer ${token}` },
      body: JSON.stringify(payload),
    });
  },

  adminGenerateAudio(token: string, exerciseId: string, model?: string): Promise<unknown> {
    const query = model ? `?model=${encodeURIComponent(model)}` : "";
    return requestJson(`/api/admin/exercises/${encodeURIComponent(exerciseId)}/generate-audio${query}`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
    });
  },

  adminApproveExercise(token: string, exerciseId: string): Promise<AdminExercise> {
    return requestJson<AdminExercise>(`/api/admin/exercises/${encodeURIComponent(exerciseId)}/approve`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
    });
  },

  adminRejectExercise(token: string, exerciseId: string): Promise<AdminExercise> {
    return requestJson<AdminExercise>(`/api/admin/exercises/${encodeURIComponent(exerciseId)}/reject`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
    });
  },

  adminArchiveExercise(token: string, exerciseId: string): Promise<void> {
    return requestJson<void>(`/api/admin/exercises/${encodeURIComponent(exerciseId)}`, {
      method: "DELETE",
      headers: { Authorization: `Bearer ${token}` },
    });
  },

  createSession(): Promise<SessionInfo> {
    return requestJson<SessionInfo>("/api/sessions", { method: "POST" });
  },

  getSession(sessionId: string): Promise<SessionInfo> {
    return requestJson<SessionInfo>(
      `/api/sessions/${encodeURIComponent(sessionId)}`
    );
  },

  getExercises(params: {
    exercise_type?: string;
    difficulty?: string;
    category?: string;
    audio_only?: boolean;
    page?: number;
    page_size?: number;
  }): Promise<ExerciseListResponse> {
    const query = new URLSearchParams();
    if (params.exercise_type) query.set("exercise_type", params.exercise_type);
    if (params.difficulty) query.set("difficulty", params.difficulty);
    if (params.category) query.set("category", params.category);
    if (params.audio_only !== undefined) {
      query.set("audio_only", String(params.audio_only));
    }
    if (params.page) query.set("page", String(params.page));
    if (params.page_size) query.set("page_size", String(params.page_size));
    const qs = query.toString();
    return requestJson<ExerciseListResponse>(
      `/api/exercises${qs ? `?${qs}` : ""}`
    );
  },

  getRandomExercise(params?: {
    exercise_type?: string;
    difficulty?: string;
    category?: string;
  }): Promise<ExercisePublic> {
    const query = new URLSearchParams();
    if (params?.exercise_type) query.set("exercise_type", params.exercise_type);
    if (params?.difficulty) query.set("difficulty", params.difficulty);
    if (params?.category) query.set("category", params.category);
    const qs = query.toString();
    return requestJson<ExercisePublic>(
      `/api/exercises/random${qs ? `?${qs}` : ""}`
    );
  },

  getExercise(exerciseId: string): Promise<ExercisePublic> {
    return requestJson<ExercisePublic>(
      `/api/exercises/${encodeURIComponent(exerciseId)}`
    );
  },

  submitDictation(payload: {
    session_id: string;
    exercise_id: string;
    submitted_answer: string;
    client_attempt_id?: string;
  }): Promise<DictationSubmitResponse> {
    return requestJson<DictationSubmitResponse>("/api/dictation/submit", {
      method: "POST",
      body: JSON.stringify(payload),
    });
  },

  recognizeHandwriting(payload: {
    image_base64?: string;
    line_images_base64?: string[];
    multi_line: boolean;
    join_mode?: "auto" | "space";
  }): Promise<HandwritingRecognizeResponse> {
    return requestJson<HandwritingRecognizeResponse>(
      "/api/dictation/recognize-handwriting",
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    );
  },

  getHistory(
    sessionId: string,
    page = 1,
    pageSize = 20
  ): Promise<HistoryListResponse> {
    return requestJson<HistoryListResponse>(
      `/api/sessions/${encodeURIComponent(sessionId)}/history?page=${page}&page_size=${pageSize}`
    );
  },

  getDashboard(sessionId: string): Promise<DashboardResponse> {
    return requestJson<DashboardResponse>(
      `/api/sessions/${encodeURIComponent(sessionId)}/dashboard`
    );
  },
};
