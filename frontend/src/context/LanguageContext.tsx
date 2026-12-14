import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from "react";

export type UiLang = "en" | "km";

const LANG_STORAGE_KEY = "khmerdictation_ui_lang";

interface LanguageContextValue {
  lang: UiLang;
  setLang: (next: UiLang) => void;
}

const LanguageContext = createContext<LanguageContextValue | undefined>(undefined);

function readInitialLang(): UiLang {
  try {
    const saved = localStorage.getItem(LANG_STORAGE_KEY);
    if (saved === "km" || saved === "en") return saved;
  } catch {
    // Ignore storage errors
  }
  return "en";
}

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<UiLang>(readInitialLang);

  const setLang = (next: UiLang) => {
    setLangState(next);
    try {
      localStorage.setItem(LANG_STORAGE_KEY, next);
    } catch {
      // Ignore storage errors
    }
  };

  // Keep the document language in sync so screen readers use the right voice.
  useEffect(() => {
    document.documentElement.lang = lang === "km" ? "km" : "en";
  }, [lang]);

  return (
    <LanguageContext.Provider value={{ lang, setLang }}>
      {children}
    </LanguageContext.Provider>
  );
}

export function useUiLang() {
  const ctx = useContext(LanguageContext);
  if (!ctx) {
    throw new Error("useUiLang must be used inside LanguageProvider");
  }
  return ctx;
}
