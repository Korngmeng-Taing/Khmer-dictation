import { useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { apiClient } from "../api/client";
import { AnswerInput } from "../components/AnswerInput";
import { AudioPlayer } from "../components/AudioPlayer";
import { DifficultyBadge } from "../components/DifficultySelector";
import { Layout } from "../components/Layout";
import { useUiLang } from "../context/LanguageContext";
import { useAnonymousSession } from "../context/SessionContext";
import type { ExercisePublic } from "../types/api";

const TTS_MODEL_STORAGE_KEY = "khmerdictation:tts_model";

function DictationPage() {
  const { exerciseId } = useParams<{ exerciseId: string }>();
  const navigate = useNavigate();
  const { lang } = useUiLang();
  const { ensureSession } = useAnonymousSession();

  const [exercise, setExercise] = useState<ExercisePublic | null>(null);
  const [selectedModel, setSelectedModel] = useState<string>(() => {
    try {
      return localStorage.getItem(TTS_MODEL_STORAGE_KEY) || "";
    } catch {
      return "";
    }
  });
  const [answer, setAnswer] = useState("");
  const [showHint, setShowHint] = useState(false);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [shuffling, setShuffling] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const attemptKeyRef = useRef<{ exerciseId: string; answer: string; id: string } | null>(null);

  useEffect(() => {
    if (!exerciseId) return;
    let cancelled = false;
    async function load() {
      setLoading(true);
      setError(null);
      setAnswer("");
      setShowHint(false);
      try {
        const data = await apiClient.getExercise(exerciseId!);
        if (!cancelled) setExercise(data);
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : "Unable to load exercise."
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [exerciseId]);

  const handleSubmit = async () => {
    if (!exercise || submitting || !answer.trim()) return;
    setSubmitting(true);
    setError(null);
    try {
      const session = await ensureSession();
      const existingKey = attemptKeyRef.current;
      const clientAttemptId =
        existingKey?.exerciseId === exercise.id && existingKey.answer === answer
          ? existingKey.id
          : crypto.randomUUID
            ? crypto.randomUUID()
            : `${Date.now()}-${Math.random().toString(36).slice(2)}`;
      attemptKeyRef.current = { exerciseId: exercise.id, answer, id: clientAttemptId };
      const result = await apiClient.submitDictation({
        session_id: session.session_id,
        exercise_id: exercise.id,
        submitted_answer: answer,
        client_attempt_id: clientAttemptId,
      });
      navigate("/results", { state: { result } });
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to submit your answer."
      );
    } finally {
      setSubmitting(false);
    }
  };

  const handleAnother = async () => {
    setShuffling(true);
    setError(null);
    try {
      const nextEx = await apiClient.getRandomExercise(
        exercise
          ? {
              exercise_type: exercise.exercise_type,
              difficulty: exercise.difficulty,
            }
          : undefined
      );
      navigate(`/practice/${encodeURIComponent(nextEx.id)}`);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to load another exercise."
      );
    } finally {
      setShuffling(false);
    }
  };

  const availableModels = exercise?.available_models ?? [];
  const activeVariant =
    availableModels.find((m) => m.model_id === selectedModel) ??
    availableModels.find((m) => m.is_default) ??
    availableModels[0] ??
    null;
  const effectiveAudioUrl = activeVariant?.audio_url ?? exercise?.audio_url ?? null;

  const handleModelChange = (modelId: string) => {
    setSelectedModel(modelId);
    try {
      localStorage.setItem(TTS_MODEL_STORAGE_KEY, modelId);
    } catch {
      // Ignore storage errors in restricted contexts
    }
  };

  return (
    <Layout>
      <div className="mx-auto max-w-4xl">
        <div className="mb-5 flex items-center justify-between gap-3">
          <Link
            to="/"
            className={`text-sm font-medium text-stone-600 transition hover:text-teal-800 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            ← {lang === "km" ? "ត្រឡប់ទៅលំហាត់" : "All Exercises"}
          </Link>

          {exercise && (
            <button
              type="button"
              onClick={handleAnother}
              disabled={shuffling}
              className={`rounded-xl border border-stone-200 bg-white px-3.5 py-1.5 text-xs font-semibold text-stone-700 transition hover:bg-stone-50 disabled:opacity-50 ${
                lang === "km" ? "font-khmer" : ""
              }`}
            >
              {shuffling
                ? "..."
                : lang === "km"
                ? "ប្តូរលំហាត់ផ្សេង"
                : "Skip / Another"}
            </button>
          )}
        </div>

        {loading && (
          <div className="h-72 animate-pulse rounded-3xl border border-stone-200/80 bg-white" />
        )}

        {error && (
          <div
            className="mb-5 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700"
            role="alert"
          >
            {error}
          </div>
        )}

        {!loading && exercise && (
          <div className="space-y-6 rounded-3xl border border-stone-200/90 bg-white p-6 shadow-sm sm:p-8">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h1
                className={`text-xl font-bold text-stone-900 ${
                  lang === "km" ? "font-khmer" : ""
                }`}
              >
                {exercise.exercise_type === "vocabulary"
                  ? lang === "km"
                    ? "សរសេរតាមអាន • វាក្យសព្ទ"
                    : "Khmer Vocabulary"
                  : lang === "km"
                  ? "សរសេរតាមអាន • ប្រយោគ"
                  : "Khmer Sentence"}
              </h1>
              <DifficultyBadge difficulty={exercise.difficulty} />
            </div>

            {availableModels.length > 1 && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-stone-200/80 bg-stone-50/70 px-4 py-2.5">
                <label
                  htmlFor="tts-model-select"
                  className={`text-xs font-semibold text-stone-700 ${
                    lang === "km" ? "font-khmer" : ""
                  }`}
                >
                  {lang === "km" ? "សំឡេង / ម៉ូដែល" : "Voice Model"}
                </label>
                <select
                  id="tts-model-select"
                  value={activeVariant?.model_id ?? ""}
                  onChange={(e) => handleModelChange(e.target.value)}
                  className="rounded-xl border border-stone-200 bg-white px-3 py-1.5 text-xs font-medium text-stone-800 shadow-sm focus:border-teal-500 focus:outline-none"
                >
                  {availableModels.map((variant) => (
                    <option key={variant.model_id} value={variant.model_id}>
                      {variant.label}
                    </option>
                  ))}
                </select>
              </div>
            )}

            <AudioPlayer
              audioUrl={effectiveAudioUrl}
              audioAvailable={exercise.audio_available}
            />

            {exercise.definition && (
              <div className="rounded-2xl border border-amber-200/80 bg-amber-50/50 px-4 py-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span
                    className={`text-xs font-medium text-amber-900/80 ${
                      lang === "km" ? "font-khmer" : ""
                    }`}
                  >
                    {showHint
                      ? exercise.exercise_type === "vocabulary"
                        ? lang === "km"
                          ? "ជំនួយអត្ថន័យ"
                          : "Definition Hint"
                        : lang === "km"
                        ? "ជំនួយពាក្យ"
                        : "Word Hint"
                      : lang === "km"
                      ? "ស្តាប់មិនច្បាស់មែនទេ?"
                      : "Audio unclear?"}
                  </span>
                  <button
                    type="button"
                    onClick={() => setShowHint((prev) => !prev)}
                    aria-expanded={showHint}
                    className={`rounded-lg border border-amber-300/80 bg-white px-3 py-1 text-xs font-semibold text-amber-900 transition hover:bg-amber-100/60 ${
                      lang === "km" ? "font-khmer" : ""
                    }`}
                  >
                    {showHint
                      ? lang === "km"
                        ? "លាក់ជំនួយ"
                        : "Hide hint"
                      : exercise.exercise_type === "vocabulary"
                      ? lang === "km"
                        ? "បង្ហាញអត្ថន័យ"
                        : "Show definition hint"
                      : lang === "km"
                      ? "បង្ហាញជំនួយពាក្យ"
                      : "Show word hint"}
                  </button>
                </div>

                {showHint && (
                  <p className="mt-2 border-t border-amber-200/70 pt-2 font-khmer text-base font-medium leading-relaxed text-stone-900">
                    {exercise.exercise_type === "sentence" && lang === "km"
                      ? exercise.definition.replace(/^(\d+)\s+words:\s*/, "$1 ពាក្យ៖ ")
                      : exercise.definition}
                  </p>
                )}
              </div>
            )}

            <AnswerInput
              value={answer}
              onChange={setAnswer}
              onSubmit={handleSubmit}
              submitting={submitting}
              exerciseType={exercise.exercise_type}
              exerciseId={exercise.id}
            />
          </div>
        )}
      </div>
    </Layout>
  );
}

export default DictationPage;
