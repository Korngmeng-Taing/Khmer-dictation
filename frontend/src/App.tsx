import { Navigate, Route, Routes } from "react-router-dom";
import { LanguageProvider } from "./context/LanguageContext";
import { SessionProvider } from "./context/SessionContext";
import DictationPage from "./pages/DictationPage";
import ExerciseSelectionPage from "./pages/ExerciseSelectionPage";
import ProgressPage from "./pages/ProgressPage";
import ResultsPage from "./pages/ResultsPage";
import AdminPage from "./pages/AdminPage";

function App() {
  return (
    <LanguageProvider>
      <SessionProvider>
        <Routes>
          <Route path="/" element={<ExerciseSelectionPage />} />
          <Route path="/practice/:exerciseId" element={<DictationPage />} />
          <Route path="/results" element={<ResultsPage />} />
          <Route path="/progress" element={<ProgressPage />} />
          <Route path="/admin" element={<AdminPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </SessionProvider>
    </LanguageProvider>
  );
}

export default App;
