import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { apiClient } from "../api/client";
import { DifficultySelector } from "../components/DifficultySelector";
import { ExerciseCard } from "../components/ExerciseCard";
import { Layout } from "../components/Layout";
import { useUiLang } from "../context/LanguageContext";
import { useAnonymousSession } from "../context/SessionContext";
import type { DashboardResponse, ExercisePublic } from "../types/api";

const PAGE_SIZE = 12;

function ExerciseSelectionPage() {
  const navigate = useNavigate();
  const { lang } = useUiLang();
  const { ensureSession } = useAnonymousSession();

  const [exerciseType, setExerciseType] = useState<string>("");
  const [difficulty, setDifficulty] = useState<string>("");
  const [page, setPage] = useState<number>(1);

  const [exercises, setExercises] = useState<ExercisePublic[]>([]);
  const [total, setTotal] = useState<number>(0);
  const [totalPages, setTotalPages] = useState<number>(0);
  const [loading, setLoading] = useState<boolean>(true);
  const [randomLoading, setRandomLoading] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [summary, setSummary] = useState<DashboardResponse | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function initSessionStats() {
      try {
        const active = await ensureSession();
        const dash = await apiClient.getDashboard(active.session_id);
        if (!cancelled) setSummary(dash);
      } catch {
        // Non-blocking: exercises can still load cleanly
      }
    }
    void initSessionStats();
    return () => {
      cancelled = true;
    };
  }, [ensureSession]);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const res = await apiClient.getExercises({
          exercise_type: exerciseType || undefined,
          difficulty: difficulty || undefined,
          audio_only: true,
          page,
          page_size: PAGE_SIZE,
        });
        if (!cancelled) {
          setExercises(res.items);
          setTotal(res.total);
          setTotalPages(res.total_pages);
        }
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error ? err.message : "Unable to load exercises."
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
  }, [exerciseType, difficulty, page]);

  const handleRandomExercise = async () => {
    setRandomLoading(true);
    setError(null);
    try {
      const ex = await apiClient.getRandomExercise({
        exercise_type: exerciseType || undefined,
        difficulty: difficulty || undefined,
      });
      navigate(`/practice/${encodeURIComponent(ex.id)}`);
    } catch (err) {
      setError(
        err instanceof Error
          ? err.message
          : "No matching exercise found for random selection."
      );
    } finally {
      setRandomLoading(false);
    }
  };

  const typeFilters = [
    { value: "", km: "ទាំងអស់", en: "All" },
    { value: "vocabulary", km: "វាក្យសព្ទ", en: "Vocabulary" },
    { value: "sentence", km: "ប្រយោគ", en: "Sentences" },
  ];

  return (
    <Layout>
      {/* Focused Hero Strip */}
      <section className="rounded-3xl border border-stone-200/80 bg-white p-6 shadow-sm sm:p-8">
        <div className="flex flex-col justify-between gap-6 sm:flex-row sm:items-center">
          <div>
            <h1
              className={`text-2xl font-bold tracking-tight text-stone-900 sm:text-3xl ${
                lang === "km" ? "font-khmer leading-relaxed" : ""
              }`}
            >
              {lang === "km"
                ? "ហាត់ស្តាប់ និងសរសេរតាមអានភាសាខ្មែរ"
                : "Khmer Dictation Studio"}
            </h1>
            <p
              className={`mt-1.5 text-sm text-stone-600 ${
                lang === "km" ? "font-khmer" : ""
              }`}
            >
              {lang === "km"
                ? "ស្តាប់សំឡេង វាយអក្សរខ្មែរ និងពិនិត្យអក្ខរាវិរុទ្ធភ្លាមៗ"
                : "Listen to spoken Khmer, type what you hear, and get instant character-level feedback."}
            </p>

            {summary && summary.total_attempts > 0 && (
              <div className="mt-3 inline-flex flex-wrap items-center gap-3 rounded-full bg-stone-100 px-3.5 py-1 text-xs font-medium text-stone-700">
                <span>
                  {total} {lang === "km" ? "មាន" : "available"}
                </span>
                <span className="text-stone-300">•</span>
                <span>
                  {summary.completed_exercises}{" "}
                  {lang === "km" ? "បានព្យាយាម" : "attempted"}
                </span>
                <span className="text-stone-300">•</span>
                <span className="text-teal-800 font-semibold">
                  {summary.average_accuracy.toFixed(1)}%{" "}
                  {lang === "km" ? "ជាមធ្យម" : "avg accuracy"}
                </span>
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={handleRandomExercise}
            disabled={randomLoading}
            className={`shrink-0 rounded-2xl bg-teal-800 px-6 py-3.5 text-sm font-semibold text-white shadow-sm transition hover:bg-teal-900 disabled:opacity-60 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {randomLoading
              ? lang === "km"
                ? "កំពុងជ្រើស..."
                : "Picking..."
              : lang === "km"
              ? "ហាត់លំហាត់ចៃដន្យ"
              : "Quick Random Practice"}
          </button>
        </div>

        {/* Filter Bar */}
        <div className="mt-6 flex flex-col gap-3 border-t border-stone-100 pt-5 sm:flex-row sm:items-center sm:justify-between">
          <div
            className="flex flex-wrap gap-1.5"
            role="group"
            aria-label={lang === "km" ? "ប្រភេទលំហាត់" : "Exercise type"}
          >
            {typeFilters.map((t) => {
              const active = exerciseType === t.value;
              return (
                <button
                  key={t.en}
                  type="button"
                  onClick={() => {
                    setExerciseType(t.value);
                    setPage(1);
                  }}
                  aria-pressed={active}
                  className={`rounded-lg px-3 py-1.5 text-xs font-medium transition sm:text-sm ${
                    lang === "km" ? "font-khmer" : ""
                  } ${
                    active
                      ? "bg-stone-900 text-white"
                      : "bg-stone-100 text-stone-700 hover:bg-stone-200/80"
                  }`}
                >
                  {lang === "km" ? t.km : t.en}
                </button>
              );
            })}
          </div>

          <DifficultySelector
            value={difficulty}
            onChange={(d) => {
              setDifficulty(d);
              setPage(1);
            }}
          />
        </div>
      </section>

      {error && (
        <div
          className="mt-6 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700"
          role="alert"
        >
          {error}
        </div>
      )}

      {loading ? (
        <div className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {Array.from({ length: 6 }).map((_, i) => (
            <div
              key={i}
              className="h-36 animate-pulse rounded-2xl border border-stone-200/70 bg-white/70"
            />
          ))}
        </div>
      ) : exercises.length === 0 ? (
        <div
          className={`mt-8 rounded-2xl border border-dashed border-stone-300 bg-white p-10 text-center text-sm text-stone-600 ${
            lang === "km" ? "font-khmer" : ""
          }`}
        >
          {lang === "km"
            ? "មិនមានលំហាត់ត្រូវនឹងតម្រងនេះទេ។"
            : "No exercises match these filters."}
        </div>
      ) : (
        <>
          <div className="mt-6 flex items-center justify-between text-xs text-stone-500">
            <span className={lang === "km" ? "font-khmer" : ""}>
              {lang === "km"
                ? `បង្ហាញ ${exercises.length} ក្នុងចំណោម ${total} លំហាត់`
                : `Showing ${exercises.length} of ${total} exercises`}
            </span>
          </div>

          <div className="mt-3 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {exercises.map((ex, i) => (
              <ExerciseCard
                key={ex.id}
                exercise={ex}
                index={(page - 1) * PAGE_SIZE + i + 1}
              />
            ))}
          </div>

          {totalPages > 1 && (
            <div className="mt-8 flex items-center justify-center gap-3">
              <button
                type="button"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                className={`rounded-xl border border-stone-200 bg-white px-4 py-2 text-sm font-medium text-stone-700 transition hover:bg-stone-50 disabled:opacity-40 ${
                  lang === "km" ? "font-khmer" : ""
                }`}
              >
                {lang === "km" ? "មុន" : "Previous"}
              </button>
              <span className="text-sm text-stone-600">
                {page} / {totalPages}
              </span>
              <button
                type="button"
                disabled={page >= totalPages}
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                className={`rounded-xl border border-stone-200 bg-white px-4 py-2 text-sm font-medium text-stone-700 transition hover:bg-stone-50 disabled:opacity-40 ${
                  lang === "km" ? "font-khmer" : ""
                }`}
              >
                {lang === "km" ? "បន្ទាប់" : "Next"}
              </button>
            </div>
          )}
        </>
      )}
    </Layout>
  );
}

export default ExerciseSelectionPage;
