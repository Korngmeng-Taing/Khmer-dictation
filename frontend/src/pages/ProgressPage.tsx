import { useEffect, useState } from "react";
import { apiClient } from "../api/client";
import { HistoryTable } from "../components/HistoryTable";
import { Layout } from "../components/Layout";
import { ProgressCard } from "../components/ProgressCard";
import { ProgressCharts } from "../components/ProgressCharts";
import { useUiLang } from "../context/LanguageContext";
import { useAnonymousSession } from "../context/SessionContext";
import type { AttemptHistoryItem, DashboardResponse } from "../types/api";

const HISTORY_PAGE_SIZE = 10;

function ProgressPage() {
  const { lang } = useUiLang();
  const { ensureSession } = useAnonymousSession();

  const [dashboard, setDashboard] = useState<DashboardResponse | null>(null);
  const [catalogTotal, setCatalogTotal] = useState<number | undefined>(
    undefined
  );
  const [historyItems, setHistoryItems] = useState<AttemptHistoryItem[]>([]);
  const [historyTotal, setHistoryTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const totalPages = Math.ceil(historyTotal / HISTORY_PAGE_SIZE);

  useEffect(() => {
    let cancelled = false;
    async function loadOverview() {
      setLoading(true);
      setError(null);
      try {
        const session = await ensureSession();
        const [dashData, exData, histData] = await Promise.all([
          apiClient.getDashboard(session.session_id),
          apiClient.getExercises({ audio_only: true, page: 1, page_size: 1 }),
          apiClient.getHistory(session.session_id, page, HISTORY_PAGE_SIZE),
        ]);
        if (!cancelled) {
          setDashboard(dashData);
          setCatalogTotal(exData.total);
          setHistoryItems(histData.items);
          setHistoryTotal(histData.total);
        }
      } catch (err) {
        if (!cancelled) {
          setError(
            err instanceof Error
              ? err.message
              : "Failed to load progress analytics."
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void loadOverview();
    return () => {
      cancelled = true;
    };
  }, [ensureSession, page]);

  return (
    <Layout>
      <div className="mb-6">
        <h1
          className={`text-2xl font-bold tracking-tight text-stone-900 ${
            lang === "km" ? "font-khmer" : ""
          }`}
        >
          {lang === "km" ? "វឌ្ឍនភាព និងប្រវត្តិ" : "Progress & History"}
        </h1>
      </div>

      {error && (
        <div
          className="mb-5 rounded-2xl border border-rose-200 bg-rose-50 p-4 text-sm text-rose-700"
          role="alert"
        >
          {error}
        </div>
      )}

      {loading && (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <div
              key={i}
              className="h-24 animate-pulse rounded-2xl border border-stone-200/80 bg-white"
            />
          ))}
        </div>
      )}

      {!loading && dashboard && (
        <div className="space-y-8">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <ProgressCard
              labelKm="ភាពត្រឹមត្រូវជាមធ្យម"
              labelEn="Average Accuracy"
              value={`${dashboard.average_accuracy.toFixed(1)}%`}
            />
            <ProgressCard
              labelKm="ពិន្ទុខ្ពស់បំផុត"
              labelEn="Best Accuracy"
              value={`${dashboard.highest_accuracy.toFixed(1)}%`}
            />
            <ProgressCard
              labelKm="លំហាត់បានបញ្ចប់"
              labelEn="Completed"
              value={dashboard.completed_exercises}
            />
            <ProgressCard
              labelKm="ការសាកល្បងសរុប"
              labelEn="Total Attempts"
              value={dashboard.total_attempts}
            />
          </div>

          <ProgressCharts
            dashboard={dashboard}
            availableExercisesCount={catalogTotal}
          />

          <section className="space-y-3">
            <h2
              className={`text-base font-semibold text-stone-900 ${
                lang === "km" ? "font-khmer" : ""
              }`}
            >
              {lang === "km" ? "ប្រវត្តិសាកល្បង" : "Recent Attempts"}
            </h2>
            <HistoryTable items={historyItems} />

            {totalPages > 1 && (
              <div className="flex items-center justify-center gap-3 pt-2">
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
          </section>
        </div>
      )}
    </Layout>
  );
}

export default ProgressPage;
