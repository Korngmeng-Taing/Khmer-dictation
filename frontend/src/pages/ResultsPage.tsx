import { useState } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { apiClient } from "../api/client";
import { DifficultyBadge } from "../components/DifficultySelector";
import { Layout } from "../components/Layout";
import { ResultPanel } from "../components/ResultPanel";
import { useUiLang } from "../context/LanguageContext";
import type { DictationSubmitResponse } from "../types/api";

interface ResultsLocationState {
  result?: DictationSubmitResponse;
}

function ResultsPage() {
  const { lang } = useUiLang();
  const location = useLocation();
  const navigate = useNavigate();
  const state = (location.state as ResultsLocationState | null) ?? null;
  const result = state?.result;

  const [loadingNext, setLoadingNext] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!result) {
    return (
      <Layout>
        <div className="mx-auto max-w-md rounded-3xl border border-stone-200 bg-white p-8 text-center">
          <h1
            className={`text-lg font-bold text-stone-900 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {lang === "km" ? "មិនទាន់មានលទ្ធផលថ្មី" : "No Recent Result"}
          </h1>
          <p
            className={`mt-2 text-sm text-stone-600 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {lang === "km"
              ? "សូមជ្រើសរើសលំហាត់មួយដើម្បីសរសេរតាមអាន។"
              : "Pick an exercise to listen and submit an answer."}
          </p>
          <Link
            to="/"
            className={`mt-5 inline-flex rounded-2xl bg-teal-800 px-5 py-2.5 text-sm font-semibold text-white hover:bg-teal-900 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {lang === "km" ? "ទៅកាន់លំហាត់" : "Browse Exercises"}
          </Link>
        </div>
      </Layout>
    );
  }

  const handleTryAgain = () => {
    navigate(`/practice/${encodeURIComponent(result.exercise_id)}`);
  };

  const handleNextExercise = async () => {
    setLoadingNext(true);
    setError(null);
    try {
      const nextEx = await apiClient.getRandomExercise({
        exercise_type: result.exercise_type,
        difficulty: result.difficulty,
      });
      navigate(`/practice/${encodeURIComponent(nextEx.id)}`);
    } catch (err) {
      // Stay on the page so the error banner below is actually visible.
      setError(
        err instanceof Error ? err.message : "Could not load another exercise."
      );
    } finally {
      setLoadingNext(false);
    }
  };

  return (
    <Layout>
      <div className="mx-auto max-w-3xl">
        <div className="mb-5 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <Link
              to="/"
              className={`text-sm font-medium text-stone-500 hover:text-teal-800 ${
                lang === "km" ? "font-khmer" : ""
              }`}
            >
              ← {lang === "km" ? "លំហាត់" : "Exercises"}
            </Link>
            <span className="text-stone-300">/</span>
            <h1
              className={`text-lg font-bold text-stone-900 ${
                lang === "km" ? "font-khmer" : ""
              }`}
            >
              {result.exercise_type === "vocabulary"
                ? lang === "km"
                  ? "លទ្ធផល • វាក្យសព្ទ"
                  : "Vocabulary Result"
                : lang === "km"
                ? "លទ្ធផល • ប្រយោគ"
                : "Sentence Result"}
            </h1>
          </div>
          <DifficultyBadge difficulty={result.difficulty} />
        </div>

        {error && (
          <div
            className="mb-4 rounded-2xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700"
            role="alert"
          >
            {error}
          </div>
        )}

        <ResultPanel
          result={result}
          onTryAgain={handleTryAgain}
          onNextExercise={handleNextExercise}
          loadingNext={loadingNext}
        />
      </div>
    </Layout>
  );
}

export default ResultsPage;
