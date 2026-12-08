import { useUiLang } from "../context/LanguageContext";

interface AccuracyDisplayProps {
  accuracy: number;
  cer: number;
  substitutions: number;
  deletions: number;
  insertions: number;
  referenceLength: number;
}

export function AccuracyDisplay({
  accuracy,
  cer,
  substitutions,
  deletions,
  insertions,
  referenceLength,
}: AccuracyDisplayProps) {
  const { lang } = useUiLang();

  const tone =
    accuracy >= 90
      ? "border-emerald-200 bg-emerald-50/70 text-emerald-900"
      : accuracy >= 70
      ? "border-amber-200 bg-amber-50/70 text-amber-900"
      : "border-rose-200 bg-rose-50/70 text-rose-900";

  return (
    <div
      className={`flex flex-col justify-between gap-5 rounded-3xl border p-6 sm:flex-row sm:items-center ${tone}`}
    >
      <div>
        <p
          className={`text-xs font-semibold uppercase tracking-wider opacity-75 ${
            lang === "km" ? "font-khmer normal-case" : ""
          }`}
        >
          {lang === "km" ? "ភាពត្រឹមត្រូវ" : "Accuracy"}
        </p>
        <p className="mt-1 text-4xl font-extrabold tracking-tight">
          {accuracy.toFixed(1)}%
        </p>
        <p className="mt-1 text-xs opacity-80">
          CER {cer.toFixed(2)}% · {referenceLength}{" "}
          {lang === "km" ? "តួអក្សរ" : "chars"}
        </p>
      </div>

      <div className="grid grid-cols-3 gap-3 sm:gap-5">
        <div className="rounded-2xl bg-white/80 px-4 py-3 text-center">
          <p
            className={`text-[11px] font-medium text-stone-500 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {lang === "km" ? "ខុស" : "Wrong"}
          </p>
          <p className="mt-0.5 text-xl font-bold text-rose-600">
            {substitutions}
          </p>
        </div>
        <div className="rounded-2xl bg-white/80 px-4 py-3 text-center">
          <p
            className={`text-[11px] font-medium text-stone-500 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {lang === "km" ? "ខ្វះ" : "Missing"}
          </p>
          <p className="mt-0.5 text-xl font-bold text-amber-600">
            {deletions}
          </p>
        </div>
        <div className="rounded-2xl bg-white/80 px-4 py-3 text-center">
          <p
            className={`text-[11px] font-medium text-stone-500 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {lang === "km" ? "លើស" : "Extra"}
          </p>
          <p className="mt-0.5 text-xl font-bold text-teal-700">
            {insertions}
          </p>
        </div>
      </div>
    </div>
  );
}
