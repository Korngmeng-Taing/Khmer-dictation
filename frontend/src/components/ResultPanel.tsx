import { useUiLang } from "../context/LanguageContext";
import type { DictationSubmitResponse } from "../types/api";
import { AccuracyDisplay } from "./AccuracyDisplay";

interface ResultPanelProps {
  result: DictationSubmitResponse;
  onTryAgain: () => void;
  onNextExercise: () => void;
  loadingNext?: boolean;
}

export function ResultPanel({
  result,
  onTryAgain,
  onNextExercise,
  loadingNext = false,
}: ResultPanelProps) {
  const { lang } = useUiLang();
  const { error_details: details } = result;
  const hasErrors =
    details.incorrect_characters.length > 0 ||
    details.missing_characters.length > 0 ||
    details.additional_characters.length > 0;

  return (
    <div className="space-y-5">
      <AccuracyDisplay
        accuracy={result.accuracy}
        cer={result.cer}
        substitutions={result.substitutions}
        deletions={result.deletions}
        insertions={result.insertions}
        referenceLength={result.reference_length}
      />

      <div className="grid gap-4 md:grid-cols-2">
        <div className="rounded-2xl border border-stone-200/90 bg-white p-5">
          <h3
            className={`text-xs font-semibold uppercase tracking-wider text-stone-500 ${
              lang === "km" ? "font-khmer normal-case" : ""
            }`}
          >
            {lang === "km" ? "ចម្លើយរបស់អ្នក" : "Your Answer"}
          </h3>
          <p className="mt-2 min-h-[2.75rem] font-khmer text-xl leading-loose text-stone-900">
            {result.submitted_answer.trim() ? (
              result.submitted_answer
            ) : (
              <span className="text-base italic text-stone-400">
                {lang === "km" ? "(ទទេ)" : "(empty)"}
              </span>
            )}
          </p>
        </div>

        <div className="rounded-2xl border border-emerald-200/90 bg-emerald-50/40 p-5">
          <h3
            className={`text-xs font-semibold uppercase tracking-wider text-emerald-800 ${
              lang === "km" ? "font-khmer normal-case" : ""
            }`}
          >
            {lang === "km" ? "ចម្លើយត្រឹមត្រូវ" : "Correct Answer"}
          </h3>
          <p className="mt-2 font-khmer text-xl leading-loose text-stone-900">
            {result.reference_text}
          </p>
        </div>
      </div>

      {/* Character-by-Character Alignment */}
      <div className="rounded-2xl border border-stone-200/90 bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3
            className={`text-sm font-semibold text-stone-900 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {lang === "km" ? "ការប្រៀបធៀបតាមតួអក្សរ" : "Character Breakdown"}
          </h3>
          <div className="flex flex-wrap gap-3 text-xs text-stone-600">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-emerald-500" />
              {lang === "km" ? "ត្រូវ" : "Correct"} ({details.correct_count})
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-rose-500" />
              {lang === "km" ? "ខុស" : "Wrong"} (
              {details.incorrect_characters.length})
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-amber-500" />
              {lang === "km" ? "ខ្វះ" : "Missing"} (
              {details.missing_characters.length})
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full bg-teal-600" />
              {lang === "km" ? "លើស" : "Extra"} (
              {details.additional_characters.length})
            </span>
          </div>
        </div>

        <div className="mt-4 flex flex-wrap gap-1.5 font-khmer text-lg leading-relaxed">
          {details.alignment.map((step, idx) => {
            if (step.op === "equal") {
              return (
                <span
                  key={idx}
                  className="rounded-md bg-emerald-50 px-1.5 py-0.5 text-emerald-900"
                >
                  {step.ref_char === " " ? "␣" : step.ref_char}
                </span>
              );
            }
            if (step.op === "replace") {
              return (
                <span
                  key={idx}
                  className="rounded-md border border-rose-300 bg-rose-50 px-1.5 py-0.5 text-rose-800"
                >
                  {step.ans_char === " " ? "␣" : step.ans_char} →{" "}
                  <strong>{step.ref_char === " " ? "␣" : step.ref_char}</strong>
                </span>
              );
            }
            if (step.op === "delete") {
              return (
                <span
                  key={idx}
                  className="rounded-md border border-amber-300 bg-amber-50 px-1.5 py-0.5 text-amber-900"
                >
                  +{step.ref_char === " " ? "␣" : step.ref_char}
                </span>
              );
            }
            return (
              <span
                key={idx}
                className="rounded-md border border-teal-300 bg-teal-50 px-1.5 py-0.5 text-teal-800 line-through"
              >
                {step.ans_char === " " ? "␣" : step.ans_char}
              </span>
            );
          })}
        </div>

        {hasErrors && (
          <div className="mt-5 grid gap-3 border-t border-stone-100 pt-4 sm:grid-cols-3">
            {details.incorrect_characters.length > 0 && (
              <div className="rounded-xl bg-rose-50/70 p-3.5">
                <h4
                  className={`text-xs font-semibold text-rose-800 ${
                    lang === "km" ? "font-khmer" : ""
                  }`}
                >
                  {lang === "km" ? "តួអក្សរខុស" : "Incorrect"} (
                  {details.incorrect_characters.length})
                </h4>
                <ul className="mt-1.5 space-y-1 font-khmer text-sm text-rose-900">
                  {details.incorrect_characters.slice(0, 10).map((item, i) => (
                    <li key={i}>
                      {item.actual_label} →{" "}
                      <strong>{item.expected_label}</strong>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {details.missing_characters.length > 0 && (
              <div className="rounded-xl bg-amber-50/70 p-3.5">
                <h4
                  className={`text-xs font-semibold text-amber-800 ${
                    lang === "km" ? "font-khmer" : ""
                  }`}
                >
                  {lang === "km" ? "តួអក្សរខ្វះ" : "Missing"} (
                  {details.missing_characters.length})
                </h4>
                <ul className="mt-1.5 flex flex-wrap gap-1.5 font-khmer text-sm text-amber-900">
                  {details.missing_characters.slice(0, 12).map((item, i) => (
                    <li
                      key={i}
                      className="rounded bg-white/80 px-2 py-0.5 font-semibold"
                    >
                      {item.expected_label}
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {details.additional_characters.length > 0 && (
              <div className="rounded-xl bg-teal-50/70 p-3.5">
                <h4
                  className={`text-xs font-semibold text-teal-800 ${
                    lang === "km" ? "font-khmer" : ""
                  }`}
                >
                  {lang === "km" ? "តួអក្សរលើស" : "Extra"} (
                  {details.additional_characters.length})
                </h4>
                <ul className="mt-1.5 flex flex-wrap gap-1.5 font-khmer text-sm text-teal-900">
                  {details.additional_characters.slice(0, 12).map((item, i) => (
                    <li
                      key={i}
                      className="rounded bg-white/80 px-2 py-0.5 font-semibold"
                    >
                      {item.actual_label}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-3 pt-1">
        <button
          type="button"
          onClick={onNextExercise}
          disabled={loadingNext}
          className={`rounded-2xl bg-teal-800 px-6 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-teal-900 disabled:opacity-60 ${
            lang === "km" ? "font-khmer" : ""
          }`}
        >
          {loadingNext
            ? lang === "km"
              ? "កំពុងផ្ទុក..."
              : "Loading..."
            : lang === "km"
            ? "លំហាត់បន្ទាប់ →"
            : "Next Exercise →"}
        </button>
        <button
          type="button"
          onClick={onTryAgain}
          className={`rounded-2xl border border-stone-300 bg-white px-5 py-3 text-sm font-semibold text-stone-700 transition hover:bg-stone-50 ${
            lang === "km" ? "font-khmer" : ""
          }`}
        >
          {lang === "km" ? "ព្យាយាមម្តងទៀត" : "Try Again"}
        </button>
      </div>
    </div>
  );
}
