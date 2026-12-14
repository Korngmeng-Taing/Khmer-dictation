import { Link } from "react-router-dom";
import { useUiLang } from "../context/LanguageContext";
import type { AttemptHistoryItem } from "../types/api";
import { DifficultyBadge } from "./DifficultySelector";

interface HistoryTableProps {
  items: AttemptHistoryItem[];
}

export function HistoryTable({ items }: HistoryTableProps) {
  const { lang } = useUiLang();

  if (items.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-stone-300 bg-white p-10 text-center">
        <p
          className={`text-sm font-medium text-stone-700 ${
            lang === "km" ? "font-khmer" : ""
          }`}
        >
          {lang === "km"
            ? "មិនទាន់មានប្រវត្តិការសាកល្បងនៅឡើយទេ។"
            : "No attempts recorded yet."}
        </p>
        <Link
          to="/"
          className={`mt-4 inline-flex rounded-xl bg-teal-800 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-teal-900 ${
            lang === "km" ? "font-khmer" : ""
          }`}
        >
          {lang === "km" ? "ចាប់ផ្តើមលំហាត់" : "Start Practicing"}
        </Link>
      </div>
    );
  }

  return (
    <div className="overflow-x-auto rounded-2xl border border-stone-200/90 bg-white shadow-sm">
      <table className="min-w-full divide-y divide-stone-200 text-left text-sm">
        <thead className="bg-stone-50/80 text-xs font-semibold text-stone-500">
          <tr>
            <th className={`px-4 py-3 ${lang === "km" ? "font-khmer" : ""}`} scope="col">
              {lang === "km" ? "ទម្រង់" : "Type"}
            </th>
            <th className={`px-4 py-3 ${lang === "km" ? "font-khmer" : ""}`} scope="col">
              {lang === "km" ? "កម្រិត" : "Level"}
            </th>
            <th className={`px-4 py-3 ${lang === "km" ? "font-khmer" : ""}`} scope="col">
              {lang === "km" ? "ចម្លើយរបស់អ្នក" : "Your Answer"}
            </th>
            <th className={`px-4 py-3 ${lang === "km" ? "font-khmer" : ""}`} scope="col">
              {lang === "km" ? "ភាពត្រឹមត្រូវ" : "Accuracy"}
            </th>
            <th className={`px-4 py-3 ${lang === "km" ? "font-khmer" : ""}`} scope="col">
              {lang === "km" ? "កាលបរិច្ឆេទ" : "Date"}
            </th>
            <th className="px-4 py-3 text-right" scope="col">
              <span className="sr-only">
                {lang === "km" ? "សកម្មភាព" : "Actions"}
              </span>
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-stone-100">
          {items.map((item) => {
            const typeText =
              item.exercise_type === "vocabulary"
                ? lang === "km"
                  ? "វាក្យសព្ទ"
                  : "Vocabulary"
                : lang === "km"
                ? "ប្រយោគ"
                : "Sentence";

            return (
              <tr key={item.attempt_id} className="hover:bg-stone-50/60">
                <td
                  className={`px-4 py-3 font-medium text-stone-800 ${
                    lang === "km" ? "font-khmer" : ""
                  }`}
                >
                  {typeText}
                </td>
                <td className="px-4 py-3">
                  <DifficultyBadge difficulty={item.difficulty} />
                </td>
                <td className="max-w-xs truncate px-4 py-3 font-khmer text-base text-stone-700">
                  {item.submitted_answer || (
                    <span className="font-sans text-xs italic text-stone-400">
                      {lang === "km" ? "(ទទេ)" : "(empty)"}
                    </span>
                  )}
                </td>
                <td className="px-4 py-3 font-semibold text-stone-900">
                  {item.accuracy.toFixed(1)}%
                </td>
                <td className="whitespace-nowrap px-4 py-3 text-xs text-stone-500">
                  {new Date(item.submitted_at).toLocaleString()}
                </td>
                <td className="whitespace-nowrap px-4 py-3 text-right">
                  <Link
                    to={`/practice/${encodeURIComponent(item.exercise_id)}`}
                    className={`text-xs font-semibold text-teal-800 hover:underline ${
                      lang === "km" ? "font-khmer" : ""
                    }`}
                  >
                    {lang === "km" ? "សាកម្តងទៀត →" : "Retry →"}
                  </Link>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
