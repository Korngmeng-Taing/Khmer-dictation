import { useState, type FormEvent, type KeyboardEvent } from "react";
import { useUiLang } from "../context/LanguageContext";
import type { ExerciseType } from "../types/api";
import { HandwritingCanvas } from "./HandwritingCanvas";

interface AnswerInputProps {
  value: string;
  onChange: (next: string) => void;
  onSubmit: () => void;
  submitting: boolean;
  exerciseType?: ExerciseType;
  exerciseId?: string;
}

export function AnswerInput({
  value,
  onChange,
  onSubmit,
  submitting,
  exerciseType = "sentence",
  exerciseId,
}: AnswerInputProps) {
  const { lang } = useUiLang();
  const [inputMode, setInputMode] = useState<"keyboard" | "handwriting">(
    "keyboard"
  );

  const handleFormSubmit = (e: FormEvent) => {
    e.preventDefault();
    onSubmit();
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (
      (e.ctrlKey || e.metaKey) &&
      e.key === "Enter" &&
      !submitting
    ) {
      e.preventDefault();
      onSubmit();
    }
  };

  const handleHandwritingRecognized = (
    recognizedText: string,
    mode: "replace" | "append",
    joinMode: "auto" | "space" = "auto"
  ) => {
    if (mode === "append" && value.trim()) {
      const separator =
        joinMode === "space" && !/\s$/.test(value) ? " " : "";
      onChange(`${value}${separator}${recognizedText}`);
    } else {
      onChange(recognizedText);
    }
  };

  return (
    <form onSubmit={handleFormSubmit} className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <label
          htmlFor="khmer-answer"
          className={`block text-sm font-semibold text-stone-800 ${
            lang === "km" ? "font-khmer" : ""
          }`}
        >
          {inputMode === "handwriting"
            ? lang === "km"
              ? "សរសេរដោយដៃ ហើយពិនិត្យអក្សរមុនផ្ញើ"
              : "Write by hand, then review text before submitting"
            : lang === "km"
            ? "វាយអ្វីដែលអ្នកបានឮជាអក្សរខ្មែរ"
            : "Type what you hear in Khmer"}
        </label>

        <div
          className="inline-flex rounded-xl bg-stone-100 p-0.5 text-xs font-semibold"
          role="group"
          aria-label={lang === "km" ? "វិធីសាស្ត្របញ្ចូល" : "Input mode"}
        >
          <button
            type="button"
            onClick={() => setInputMode("keyboard")}
            aria-pressed={inputMode === "keyboard"}
            className={`rounded-lg px-3 py-1.5 transition ${
              lang === "km" ? "font-khmer" : ""
            } ${
              inputMode === "keyboard"
                ? "bg-white text-teal-900 shadow-sm"
                : "text-stone-600 hover:text-stone-900"
            }`}
          >
            {lang === "km" ? "វាយអក្សរ" : "Keyboard"}
          </button>
          <button
            type="button"
            onClick={() => setInputMode("handwriting")}
            aria-pressed={inputMode === "handwriting"}
            className={`rounded-lg px-3 py-1.5 transition ${
              lang === "km" ? "font-khmer" : ""
            } ${
              inputMode === "handwriting"
                ? "bg-white text-teal-900 shadow-sm"
                : "text-stone-600 hover:text-stone-900"
            }`}
          >
            {lang === "km" ? "សរសេរដោយដៃ" : "Write by Hand"}
          </button>
        </div>
      </div>

      {inputMode === "handwriting" && (
        <HandwritingCanvas
          exerciseType={exerciseType}
          exerciseId={exerciseId}
          disabled={submitting}
          hasExistingAnswer={value.trim().length > 0}
          onRecognized={handleHandwritingRecognized}
        />
      )}

      <div>
        {inputMode === "handwriting" && (
          <p
            className={`mb-1.5 text-xs font-medium text-stone-500 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {lang === "km"
              ? "អក្សរដែលស្គាល់បាន (អាចកែសម្រួលមុនផ្ញើ)"
              : "Recognized Khmer text (editable before submit)"}
          </p>
        )}
        <textarea
          id="khmer-answer"
          rows={inputMode === "handwriting" ? 2 : 3}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={submitting}
          placeholder={
            lang === "km" ? "សរសេរនៅទីនេះ..." : "Type Khmer Unicode here..."
          }
          className="w-full rounded-2xl border border-stone-300 bg-white px-4 py-3.5 font-khmer text-xl leading-loose text-stone-900 shadow-sm placeholder:text-stone-400 focus:border-teal-700 focus:outline-none focus:ring-2 focus:ring-teal-700/20 disabled:bg-stone-100"
        />
        <div className="mt-1.5 flex items-center justify-between text-xs text-stone-400">
          <span>
            {value.length} {lang === "km" ? "តួអក្សរ" : "chars"}
          </span>
          <span>Ctrl+Enter</span>
        </div>
      </div>

      <button
        type="submit"
        disabled={submitting}
        className={`w-full rounded-2xl bg-teal-800 px-6 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-teal-900 disabled:cursor-not-allowed disabled:opacity-60 sm:w-auto ${
          lang === "km" ? "font-khmer" : ""
        }`}
      >
        {submitting
          ? lang === "km"
            ? "កំពុងពិនិត្យ..."
            : "Checking..."
          : lang === "km"
          ? "ផ្ញើចម្លើយ"
          : "Submit Answer"}
      </button>
    </form>
  );
}
