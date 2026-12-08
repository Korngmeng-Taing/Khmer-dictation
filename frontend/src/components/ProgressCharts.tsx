import { useUiLang } from "../context/LanguageContext";
import type { DashboardResponse } from "../types/api";
import { DIFFICULTY_LABELS } from "./DifficultySelector";

interface ProgressChartsProps {
  dashboard: DashboardResponse;
  availableExercisesCount?: number;
}

export function ProgressCharts({
  dashboard,
  availableExercisesCount,
}: ProgressChartsProps) {
  const { lang } = useUiLang();
  const points = dashboard.activity_over_time;
  const width = 560;
  const height = 180;
  const pad = 24;

  const polylinePoints =
    points.length > 0
      ? points
          .map((pt, idx) => {
            const x =
              points.length === 1
                ? width / 2
                : pad + (idx / (points.length - 1)) * (width - pad * 2);
            const y =
              height -
              pad -
              (Math.min(100, Math.max(0, pt.accuracy)) / 100) *
                (height - pad * 2);
            return `${x.toFixed(1)},${y.toFixed(1)}`;
          })
          .join(" ")
      : "";

  const completionPct =
    availableExercisesCount && availableExercisesCount > 0
      ? Math.min(
          100,
          Math.round((dashboard.completed_exercises / availableExercisesCount) * 100)
        )
      : null;

  return (
    <div className="grid gap-5 lg:grid-cols-3">
      {/* 1. Accuracy Over Time */}
      <div className="rounded-2xl border border-stone-200/90 bg-white p-5 shadow-sm lg:col-span-2">
        <h3
          className={`text-sm font-semibold text-stone-900 ${
            lang === "km" ? "font-khmer" : ""
          }`}
        >
          {lang === "km" ? "ភាពត្រឹមត្រូវតាមពេលវេលា" : "Accuracy Over Time"}
        </h3>
        {points.length === 0 ? (
          <p
            className={`mt-10 text-center text-xs text-stone-400 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {lang === "km"
              ? "សូមធ្វើលំហាត់ដើម្បីបង្ហាញក្រាហ្វិក"
              : "Complete exercises to plot accuracy over time."}
          </p>
        ) : (
          <div className="mt-3 overflow-x-auto">
            <svg
              viewBox={`0 0 ${width} ${height}`}
              className="h-44 w-full"
              role="img"
              aria-label="Accuracy over time chart"
            >
              <line
                x1={pad}
                y1={height - pad}
                x2={width - pad}
                y2={height - pad}
                stroke="#d6d3d1"
                strokeWidth="1"
              />
              <line
                x1={pad}
                y1={pad}
                x2={pad}
                y2={height - pad}
                stroke="#d6d3d1"
                strokeWidth="1"
              />
              {points.length > 1 && (
                <polyline
                  fill="none"
                  stroke="#115e59"
                  strokeWidth="3"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                  points={polylinePoints}
                />
              )}
              {points.map((pt, idx) => {
                const x =
                  points.length === 1
                    ? width / 2
                    : pad + (idx / (points.length - 1)) * (width - pad * 2);
                const y =
                  height -
                  pad -
                  (Math.min(100, Math.max(0, pt.accuracy)) / 100) *
                    (height - pad * 2);
                return (
                  <circle
                    key={pt.attempt_id}
                    cx={x}
                    cy={y}
                    r="4.5"
                    fill="#115e59"
                  >
                    <title>{`${pt.accuracy.toFixed(1)}% (${pt.difficulty})`}</title>
                  </circle>
                );
              })}
            </svg>
          </div>
        )}
      </div>

      {/* 2. Completion & Difficulty Stack */}
      <div className="flex flex-col gap-5">
        <div className="rounded-2xl border border-stone-200/90 bg-white p-5 shadow-sm">
          <h3
            className={`text-sm font-semibold text-stone-900 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {lang === "km" ? "វឌ្ឍនភាពលំហាត់" : "Completion"}
          </h3>
          <div className="mt-4 flex items-baseline justify-between">
            <span className="text-3xl font-extrabold text-teal-800">
              {dashboard.completed_exercises}
            </span>
            {availableExercisesCount !== undefined && (
              <span className="text-xs text-stone-500">
                / {availableExercisesCount}{" "}
                {lang === "km" ? "លំហាត់" : "exercises"}
              </span>
            )}
          </div>
          {completionPct !== null && (
            <div className="mt-3">
              <div className="h-2.5 w-full overflow-hidden rounded-full bg-stone-100">
                <div
                  className="h-full rounded-full bg-teal-700 transition-all"
                  style={{ width: `${completionPct}%` }}
                />
              </div>
              <p className="mt-1.5 text-xs text-stone-500">
                {completionPct}% {lang === "km" ? "បានបញ្ចប់" : "completed"}
              </p>
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-stone-200/90 bg-white p-5 shadow-sm">
          <h3
            className={`text-sm font-semibold text-stone-900 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {lang === "km" ? "តាមកម្រិត" : "By Difficulty"}
          </h3>
          {dashboard.accuracy_by_difficulty.length === 0 ? (
            <p
              className={`mt-4 text-xs text-stone-400 ${
                lang === "km" ? "font-khmer" : ""
              }`}
            >
              {lang === "km" ? "មិនទាន់មានទិន្នន័យ" : "No attempts yet."}
            </p>
          ) : (
            <div className="mt-3 space-y-2.5">
              {dashboard.accuracy_by_difficulty.map((item) => {
                const lbl = DIFFICULTY_LABELS[item.difficulty];
                return (
                  <div key={item.difficulty}>
                    <div className="flex justify-between text-xs font-medium text-stone-700">
                      <span className={lang === "km" ? "font-khmer" : ""}>
                        {lbl
                          ? lang === "km"
                            ? lbl.km
                            : lbl.en
                          : item.difficulty}{" "}
                        ({item.attempts})
                      </span>
                      <span>{item.average_accuracy.toFixed(1)}%</span>
                    </div>
                    <div className="mt-1 h-2 w-full overflow-hidden rounded-full bg-stone-100">
                      <div
                        className="h-full rounded-full bg-emerald-600"
                        style={{
                          width: `${Math.min(100, item.average_accuracy)}%`,
                        }}
                      />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
