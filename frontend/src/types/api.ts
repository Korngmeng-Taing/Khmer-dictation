export type Difficulty = "beginner" | "intermediate" | "advanced";
export type ExerciseType = "vocabulary" | "sentence";

export interface AdminExercise {
  id: string;
  exercise_type: ExerciseType;
  reference_text: string;
  difficulty: Difficulty;
  category: string;
  category_display_name: string;
  meaning: string | null;
  review_status: string;
  is_active: boolean;
  audio_status: string;
  audio_url: string | null;
  audio_duration: number | null;
  audio_sample_rate: number | null;
  audio_format: string | null;
  model_name: string | null;
  tts_job_id: string | null;
  tts_job_status: string | null;
  tts_started_at: string | null;
  tts_completed_at: string | null;
  tts_generation_seconds: number | null;
  tts_error: string | null;
  available_models?: string[];
}

export interface AdminAudioDiagnostics {
  exercise_id: string;
  audio_status: string;
  model_name: string | null;
  generation_status: string | null;
  generation_started_at: string | null;
  generation_completed_at: string | null;
  generation_seconds: number | null;
  storage_location: string | null;
  storage_available: boolean;
  storage_error: string | null;
  file_size: number | null;
  duration: number | null;
  sample_rate: number | null;
  channels: number | null;
  audio_format: string | null;
  validation_status: string;
  validation_issues: string[];
  peak_amplitude: number | null;
  rms_energy: number | null;
  is_silent: boolean | null;
}

export interface SessionInfo {
  session_id: string;
  created_at: string;
  last_active_at: string;
  is_authenticated: boolean;
  privacy_notice: string;
}

export interface ExerciseAudioVariant {
  model_id: string;
  label: string;
  audio_url: string;
  duration: number | null;
  is_default: boolean;
}

export interface TTSModelOption {
  id: string;
  label: string;
  backend: string;
  is_default: boolean;
}

export interface ExercisePublic {
  id: string;
  exercise_type: ExerciseType;
  difficulty: Difficulty;
  category: string;
  category_display_name: string;
  audio_url: string | null;
  audio_available: boolean;
  duration: number | null;
  source_dataset: string;
  topic: string | null;
  subtopic: string | null;
  definition?: string | null;
  available_models?: ExerciseAudioVariant[];
}

export interface ExerciseListResponse {
  items: ExercisePublic[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface AlignmentOp {
  op: "equal" | "replace" | "delete" | "insert";
  ref_char: string | null;
  ans_char: string | null;
  ref_index: number | null;
  ans_index: number | null;
}

export interface ErrorDetails {
  comparison_unit: string;
  correct_count: number;
  correct_characters: Array<{ char: string; label: string; ref_index: number }>;
  incorrect_characters: Array<{
    expected: string;
    expected_label: string;
    actual: string;
    actual_label: string;
    ref_index: number;
    ans_index: number;
  }>;
  missing_characters: Array<{
    expected: string;
    expected_label: string;
    ref_index: number;
  }>;
  additional_characters: Array<{
    actual: string;
    actual_label: string;
    ans_index: number;
  }>;
  alignment: AlignmentOp[];
  grapheme_summary: {
    reference_graphemes: number;
    answer_graphemes: number;
    grapheme_cer: number;
    grapheme_accuracy: number;
  };
}

export interface DictationSubmitResponse {
  attempt_id: string;
  session_id: string;
  exercise_id: string;
  exercise_type: ExerciseType;
  difficulty: Difficulty;
  category: string;
  reference_text: string;
  submitted_answer: string;
  normalized_reference: string;
  normalized_answer: string;
  reference_length: number;
  substitutions: number;
  deletions: number;
  insertions: number;
  cer: number;
  accuracy: number;
  error_details: ErrorDetails;
  meaning: string | null;
  submitted_at: string;
}

export interface AttemptHistoryItem {
  attempt_id: string;
  exercise_id: string;
  exercise_type: ExerciseType;
  difficulty: Difficulty;
  category: string;
  category_display_name: string;
  submitted_answer: string;
  reference_text: string;
  cer: number;
  accuracy: number;
  submitted_at: string;
}

export interface HistoryListResponse {
  session_id: string;
  items: AttemptHistoryItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface DifficultyProgress {
  difficulty: Difficulty;
  attempts: number;
  average_accuracy: number;
}

export interface CategoryProgress {
  category: string;
  display_name: string;
  attempts: number;
  average_accuracy: number;
}

export interface ActivityPoint {
  attempt_id: string;
  submitted_at: string;
  accuracy: number;
  cer: number;
  difficulty: Difficulty;
  category: string;
}

export interface DashboardResponse {
  session_id: string;
  total_attempts: number;
  completed_exercises: number;
  average_accuracy: number;
  highest_accuracy: number;
  accuracy_by_difficulty: DifficultyProgress[];
  accuracy_by_category: CategoryProgress[];
  recent_attempts: AttemptHistoryItem[];
  activity_over_time: ActivityPoint[];
}

export interface HandwritingRecognizeResponse {
  text: string;
  line_count: number;
  lines?: string[];
  model_id: string;
}
