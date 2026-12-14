import { useUiLang } from "../context/LanguageContext";
import type { Difficulty } from "../types/api";

interface DifficultySelectorProps {
  value: string;
  onChange: (difficulty: string) => void;
}

const OPTIONS: Array<{ value: string; km: string; en: string }> = [
  { value: "", km: "គ្រប់កម្រិត", en: "All Levels" },
  { value: "beginner", km: "ដំបូង", en: "Beginner" },
  { value: "intermediate", km: "មធ្យម", en: "Intermediate" },
  { value: "advanced", km: "ខ្ពស់", en: "Advanced" },
];

export const DIFFICULTY_LABELS: Record<string, { km: string; en: string }> = {
  beginner: { km: "ដំបូង", en: "Beginner" },
  intermediate: { km: "មធ្យម", en: "Intermediate" },
  advanced: { km: "ខ្ពស់", en: "Advanced" },
};

export function DifficultyBadge({ difficulty }: { difficulty: Difficulty | string }) {
  const { lang } = useUiLang();
  const styles: Record<string, string> = {
    beginner: "bg-emerald-50 text-emerald-800 border-emerald-200/80",
    intermediate: "bg-amber-50 text-amber-800 border-amber-200/80",
    advanced: "bg-rose-50 text-rose-800 border-rose-200/80",
  };
  const label = DIFFICULTY_LABELS[difficulty];
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${
        lang === "km" ? "font-khmer" : ""
      } ${styles[difficulty] ?? "border-stone-200 bg-stone-100 text-stone-700"}`}
    >
      {label ? (lang === "km" ? label.km : label.en) : difficulty}
    </span>
  );
}

export function DifficultySelector({ value, onChange }: DifficultySelectorProps) {
  const { lang } = useUiLang();

  return (
    <div
      className="flex flex-wrap gap-1.5"
      role="group"
      aria-label={lang === "km" ? "កម្រិតលំបាក" : "Difficulty filter"}
    >
      {OPTIONS.map((opt) => {
        const active = value === opt.value;
        return (
          <button
            key={opt.en}
            type="button"
            onClick={() => onChange(opt.value)}
            aria-pressed={active}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium transition sm:text-sm ${
              lang === "km" ? "font-khmer" : ""
            } ${
              active
                ? "bg-teal-800 text-white shadow-sm"
                : "bg-stone-100 text-stone-700 hover:bg-stone-200/80"
            }`}
          >
            {lang === "km" ? opt.km : opt.en}
          </button>
        );
      })}
    </div>
  );
}
