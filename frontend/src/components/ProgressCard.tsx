import { useUiLang } from "../context/LanguageContext";

interface ProgressCardProps {
  labelKm: string;
  labelEn: string;
  value: string | number;
}

export function ProgressCard({
  labelKm,
  labelEn,
  value,
}: ProgressCardProps) {
  const { lang } = useUiLang();

  return (
    <div className="rounded-2xl border border-stone-200/90 bg-white p-5 shadow-sm">
      <p
        className={`text-xs font-medium text-stone-500 ${
          lang === "km" ? "font-khmer" : ""
        }`}
      >
        {lang === "km" ? labelKm : labelEn}
      </p>
      <p className="mt-2 text-3xl font-extrabold tracking-tight text-stone-900">
        {value}
      </p>
    </div>
  );
}
