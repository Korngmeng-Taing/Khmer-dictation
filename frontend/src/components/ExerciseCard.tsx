import { Link } from "react-router-dom";
import { useUiLang } from "../context/LanguageContext";
import type { ExercisePublic } from "../types/api";
import { DifficultyBadge } from "./DifficultySelector";

interface ExerciseCardProps {
  exercise: ExercisePublic;
  index: number;
}

export function ExerciseCard({ exercise, index }: ExerciseCardProps) {
  const { lang } = useUiLang();
  const isVocab = exercise.exercise_type === "vocabulary";
  const numberLabel = `#${String(index).padStart(2, "0")}`;

  const typeLabel = isVocab
    ? lang === "km"
      ? "វាក្យសព្ទ"
      : "Vocabulary"
    : lang === "km"
    ? "ប្រយោគ"
    : "Sentence";

  return (
    <Link
      to={`/practice/${encodeURIComponent(exercise.id)}`}
      className="group flex flex-col justify-between rounded-2xl border border-stone-200/90 bg-white p-5 transition hover:-translate-y-0.5 hover:border-teal-600/50 hover:shadow-md"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="font-mono text-xs font-semibold text-stone-400 group-hover:text-teal-700">
          {numberLabel}
        </span>
        <DifficultyBadge difficulty={exercise.difficulty} />
      </div>

      <div className="mt-4">
        <h3
          className={`text-base font-semibold text-stone-900 ${
            lang === "km" ? "font-khmer" : ""
          }`}
        >
          {typeLabel}
        </h3>
        {exercise.duration ? (
          <p className="mt-1 text-xs text-stone-500">
            {exercise.duration.toFixed(1)}s {lang === "km" ? "សំឡេង" : "audio"}
          </p>
        ) : null}
      </div>

      <div
        className={`mt-5 flex items-center justify-between border-t border-stone-100 pt-3 text-xs font-semibold text-teal-800 ${
          lang === "km" ? "font-khmer" : ""
        }`}
      >
        <span>{lang === "km" ? "ចាប់ផ្តើមសរសេរ" : "Practice"}</span>
        <span className="transition-transform group-hover:translate-x-0.5">
          →
        </span>
      </div>
    </Link>
  );
}
