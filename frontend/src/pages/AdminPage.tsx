import { FormEvent, useEffect, useState } from "react";
import { apiClient } from "../api/client";
import { AdminAudioPlayer } from "../components/AdminAudioPlayer";
import type { AdminExercise } from "../types/api";

const TOKEN_KEY = "khmerdictation_admin_token";

function AdminPage() {
  const [token, setToken] = useState(() => sessionStorage.getItem(TOKEN_KEY) ?? "");
  const [draftToken, setDraftToken] = useState(token);
  const [items, setItems] = useState<AdminExercise[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState({
    exercise_type: "vocabulary" as "vocabulary" | "sentence",
    reference_text: "",
    meaning: "",
    difficulty: "beginner",
  });

  const load = async (activeToken = token) => {
    if (!activeToken) return;
    try {
      setItems(await apiClient.adminListExercises(activeToken));
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load admin exercises.");
    }
  };

  useEffect(() => {
    void load();
    if (!token) return;
    const timer = window.setInterval(() => void load(), 5000);
    return () => window.clearInterval(timer);
  }, [token]);

  const login = (event: FormEvent) => {
    event.preventDefault();
    sessionStorage.setItem(TOKEN_KEY, draftToken.trim());
    setToken(draftToken.trim());
  };

  const create = async (event: FormEvent) => {
    event.preventDefault();
    try {
      if (editingId) {
        await apiClient.adminUpdateExercise(token, editingId, form);
      } else {
        await apiClient.adminCreateExercise(token, form);
      }
      setForm({ ...form, reference_text: "", meaning: "" });
      setEditingId(null);
      setMessage(editingId ? "Exercise updated and returned to draft." : "Exercise created as a draft.");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to create exercise.");
    }
  };

  const action = async (work: () => Promise<unknown>, success: string) => {
    try {
      await work();
      setMessage(success);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Admin action failed.");
    }
  };

  if (!token) {
    return (
      <main className="mx-auto mt-16 max-w-md rounded-3xl border border-stone-200 bg-white p-8 shadow-sm">
        <h1 className="text-2xl font-bold">Admin sign in</h1>
        <p className="mt-2 text-sm text-stone-600">Enter the configured admin API key.</p>
        <form onSubmit={login} className="mt-6 space-y-4">
          <input type="password" value={draftToken} onChange={(e) => setDraftToken(e.target.value)} className="w-full rounded-xl border border-stone-300 px-3 py-2" placeholder="Admin API key" />
          <button className="w-full rounded-xl bg-teal-800 px-4 py-2 font-semibold text-white">Continue</button>
        </form>
      </main>
    );
  }

  return (
    <main className="mx-auto max-w-6xl space-y-8 px-4 py-8">
      <div className="flex items-center justify-between">
        <div><h1 className="text-3xl font-bold">Exercise administration</h1><p className="mt-1 text-sm text-stone-600">Create, generate, review, and publish exercises.</p></div>
        <button type="button" onClick={() => { sessionStorage.removeItem(TOKEN_KEY); setToken(""); }} className="rounded-xl border border-stone-300 px-3 py-2 text-sm">Sign out</button>
      </div>
      {error && <div className="rounded-xl border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">{error}</div>}
      {message && <div className="rounded-xl border border-teal-200 bg-teal-50 p-3 text-sm text-teal-800">{message}</div>}

      <section className="rounded-3xl border border-stone-200 bg-white p-6 shadow-sm">
        <h2 className="text-xl font-semibold">{editingId ? "Edit exercise" : "Create exercise"}</h2>
        <form onSubmit={create} className="mt-4 grid gap-4 md:grid-cols-2">
          <select value={form.exercise_type} onChange={(e) => setForm({ ...form, exercise_type: e.target.value as "vocabulary" | "sentence" })} className="rounded-xl border border-stone-300 px-3 py-2"><option value="vocabulary">Vocabulary</option><option value="sentence">Sentence</option></select>
          <select value={form.difficulty} onChange={(e) => setForm({ ...form, difficulty: e.target.value })} className="rounded-xl border border-stone-300 px-3 py-2"><option value="beginner">Beginner</option><option value="intermediate">Intermediate</option><option value="advanced">Advanced</option></select>
          <input required value={form.reference_text} onChange={(e) => setForm({ ...form, reference_text: e.target.value })} className="rounded-xl border border-stone-300 px-3 py-2 font-khmer" placeholder="Khmer reference text" />
          {form.exercise_type === "vocabulary" && <input value={form.meaning} onChange={(e) => setForm({ ...form, meaning: e.target.value })} className="rounded-xl border border-stone-300 px-3 py-2 font-khmer" placeholder="Khmer meaning" />}
          <button className="rounded-xl bg-teal-800 px-4 py-2 font-semibold text-white">{editingId ? "Save changes" : "Create draft"}</button>
          {editingId && <button type="button" onClick={() => { setEditingId(null); setForm({ ...form, reference_text: "", meaning: "" }); }} className="rounded-xl border border-stone-300 px-4 py-2">Cancel edit</button>}
        </form>
      </section>

      <section className="overflow-hidden rounded-3xl border border-stone-200 bg-white shadow-sm">
        <div className="border-b border-stone-100 p-6"><h2 className="text-xl font-semibold">Exercises</h2></div>
        <div className="divide-y divide-stone-100">
          {items.map((item) => (
            <div key={item.id} className="space-y-4 p-5">
              <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
                <div><div className="font-khmer text-lg">{item.reference_text}</div><div className="mt-1 text-sm text-stone-500">{item.meaning && `${item.meaning} · `}{item.difficulty} · {item.review_status} · audio: {item.audio_status}</div></div>
                <div className="text-sm text-stone-500">TTS: {item.tts_job_status ?? "not queued"}{item.tts_error && <span className="ml-2 text-rose-700">({item.tts_error})</span>}</div>
                <div className="flex flex-wrap gap-2">
                  <button type="button" onClick={() => { setEditingId(item.id); setForm({ exercise_type: item.exercise_type, reference_text: item.reference_text, meaning: item.meaning ?? "", difficulty: item.difficulty }); window.scrollTo({ top: 0, behavior: "smooth" }); }} className="rounded-lg border border-stone-300 px-3 py-2 text-sm">Edit</button>
                  <button type="button" onClick={() => void action(() => apiClient.adminGenerateAudio(token, item.id), "TTS job queued.")} className="rounded-lg bg-amber-100 px-3 py-2 text-sm text-amber-900">Generate voice</button>
                  <button type="button" disabled={item.audio_status !== "generated"} onClick={() => void action(() => apiClient.adminApproveExercise(token, item.id), "Exercise published.")} className="rounded-lg bg-teal-100 px-3 py-2 text-sm text-teal-900 disabled:opacity-40">Approve</button>
                  <button type="button" onClick={() => void action(() => apiClient.adminRejectExercise(token, item.id), "Exercise rejected.")} className="rounded-lg bg-rose-100 px-3 py-2 text-sm text-rose-900">Reject</button>
                  <button type="button" onClick={() => void action(() => apiClient.adminArchiveExercise(token, item.id), "Exercise archived.")} className="rounded-lg border border-stone-300 px-3 py-2 text-sm">Archive</button>
                </div>
              </div>
              <AdminAudioPlayer
                exerciseId={item.id}
                token={token}
                audioStatus={item.audio_status}
                onRegenerated={() => void load()}
              />
            </div>
          ))}
          {items.length === 0 && <p className="p-6 text-sm text-stone-500">No exercises yet.</p>}
        </div>
      </section>
    </main>
  );
}

export default AdminPage;
