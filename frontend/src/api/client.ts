import type {
  CategoryItem,
  DashboardResponse,
  DictationSubmitResponse,
  ExerciseListResponse,
  ExercisePublic,
  HandwritingRecognizeResponse,
  HistoryListResponse,
  SessionInfo,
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
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers ?? {}),
      },
      ...init,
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
      }
    } catch {
      // ignore non-JSON error bodies
    }
    throw new ApiError(detail, response.status);
  }

  return (await response.json()) as T;
}

export const apiClient = {
  createSession(): Promise<SessionInfo> {
    return requestJson<SessionInfo>("/api/sessions", { method: "POST" });
  },

  getSession(sessionId: string): Promise<SessionInfo> {
    return requestJson<SessionInfo>(
      `/api/sessions/${encodeURIComponent(sessionId)}`
    );
  },

  getCategories(): Promise<CategoryItem[]> {
    return requestJson<CategoryItem[]>("/api/categories");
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
