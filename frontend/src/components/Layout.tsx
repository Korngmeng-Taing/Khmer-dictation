import { Link, useLocation } from "react-router-dom";
import { type ReactNode } from "react";
import { useUiLang } from "../context/LanguageContext";

export function Layout({ children }: { children: ReactNode }) {
  const { lang, setLang } = useUiLang();
  const { pathname } = useLocation();
  const isProgress = pathname.startsWith("/progress");

  const navItems = [
    {
      to: "/",
      active: !isProgress,
      label: lang === "km" ? "អនុវត្ត" : "Practice",
    },
    {
      to: "/progress",
      active: isProgress,
      label: lang === "km" ? "វឌ្ឍនភាព" : "Progress",
    },
  ];

  return (
    <div className="flex min-h-screen flex-col bg-[#FAF8F5] font-sans text-stone-900">
      <header className="sticky top-0 z-20 border-b border-stone-200/80 bg-[#FAF8F5]/90 backdrop-blur-md">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <Link to="/" className="flex items-center gap-2.5 group">
            <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-800 font-khmer text-sm font-bold text-amber-50 shadow-sm transition group-hover:bg-teal-900">
              ខ្មែរ
            </span>
            <div className="leading-tight">
              <span className="block font-semibold tracking-tight text-stone-900">
                {lang === "km" ? (
                  <span className="font-khmer">សរសេរតាមអាន</span>
                ) : (
                  "KhmerDictation"
                )}
              </span>
            </div>
          </Link>

          <div className="flex items-center gap-3">
            <nav className="flex items-center gap-1 rounded-xl bg-stone-200/60 p-1">
              {navItems.map((item) => (
                <Link
                  key={item.to}
                  to={item.to}
                  className={`rounded-lg px-3.5 py-1.5 text-sm font-medium transition ${
                    lang === "km" ? "font-khmer" : ""
                  } ${
                    item.active
                      ? "bg-white text-teal-900 shadow-sm"
                      : "text-stone-600 hover:text-stone-900"
                  }`}
                >
                  {item.label}
                </Link>
              ))}
            </nav>

            <div
              className="flex items-center rounded-xl border border-stone-200 bg-white p-0.5 text-xs font-semibold shadow-sm"
              role="group"
              aria-label={lang === "km" ? "ភាសាប្រើប្រាស់" : "Interface language"}
            >
              <button
                type="button"
                onClick={() => setLang("en")}
                aria-pressed={lang === "en"}
                className={`rounded-lg px-2.5 py-1 transition ${
                  lang === "en"
                    ? "bg-teal-800 text-white"
                    : "text-stone-600 hover:text-stone-900"
                }`}
              >
                EN
              </button>
              <button
                type="button"
                onClick={() => setLang("km")}
                aria-pressed={lang === "km"}
                className={`rounded-lg px-2.5 py-1 font-khmer transition ${
                  lang === "km"
                    ? "bg-teal-800 text-white"
                    : "text-stone-600 hover:text-stone-900"
                }`}
              >
                ខ្មែរ
              </button>
            </div>
          </div>
        </div>
      </header>

      <main className="mx-auto w-full max-w-5xl flex-1 px-4 py-8 sm:px-6">
        {children}
      </main>

      <footer className="border-t border-stone-200/70 py-4 text-center text-xs text-stone-500">
        <div className="mx-auto max-w-5xl px-4">
          {lang === "km" ? (
            <span className="font-khmer">
              រក្សាទុកក្នុងកម្មវិធីរុករកដោយស្វ័យប្រវត្តិ • មិនចាំបាច់ចុះឈ្មោះ
            </span>
          ) : (
            "Saved automatically in this browser · No account required"
          )}
        </div>
      </footer>
    </div>
  );
}
