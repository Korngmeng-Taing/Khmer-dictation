import { useCallback, useEffect, useRef, useState } from "react";
import { apiClient } from "../api/client";
import type { AdminAudioDiagnostics } from "../types/api";

interface AdminAudioPlayerProps {
  exerciseId: string;
  token: string;
  audioStatus: string;
  selectedModel?: string;
  selectedModelLabel?: string;
  availableModels?: string[];
  onRegenerated?: () => void;
}

function formatTime(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return "0:00.00";
  const minutes = Math.floor(seconds / 60);
  const rest = seconds % 60;
  const fractionDigits = seconds < 10 ? 2 : seconds < 60 ? 1 : 0;
  const secondText =
    fractionDigits > 0
      ? rest.toFixed(fractionDigits).padStart(fractionDigits + 3, "0")
      : String(Math.floor(rest)).padStart(2, "0");
  return `${minutes}:${secondText}`;
}

function formatBytes(bytes: number | null): string {
  if (bytes === null || !Number.isFinite(bytes)) return "—";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function valueText(value: string | number | boolean | null | undefined): string {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "boolean") return value ? "yes" : "no";
  return String(value);
}

export function AdminAudioPlayer({
  exerciseId,
  token,
  audioStatus,
  selectedModel,
  selectedModelLabel,
  availableModels,
  onRegenerated,
}: AdminAudioPlayerProps) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const mountedRef = useRef(true);
  const [retryKey, setRetryKey] = useState(0);
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [volume, setVolume] = useState(1);
  const [diagnostics, setDiagnostics] = useState<AdminAudioDiagnostics | null>(null);
  const [diagnosticsError, setDiagnosticsError] = useState<string | null>(null);
  const [regenerating, setRegenerating] = useState(false);
  const [regenerateStatus, setRegenerateStatus] = useState<string | null>(null);

  const hasModelAudio = selectedModel
    ? (availableModels ?? []).includes(selectedModel)
    : audioStatus === "generated";
  const modelLabel = selectedModelLabel ?? selectedModel ?? "default model";

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    if (!hasModelAudio) {
      setBlobUrl(null);
      setDiagnostics(null);
      setError(null);
      setDiagnosticsError(null);
      return;
    }
    let cancelled = false;
    let objectUrl: string | null = null;
    setLoading(true);
    setError(null);
    setDiagnosticsError(null);
    setCurrentTime(0);
    setDuration(0);

    void (async () => {
      try {
        const [blob, diag] = await Promise.allSettled([
          apiClient.adminGetAudio(token, exerciseId, selectedModel),
          apiClient.adminGetAudioDiagnostics(token, exerciseId, selectedModel),
        ]);
        if (cancelled) return;
        if (blob.status === "fulfilled") {
          objectUrl = URL.createObjectURL(blob.value);
          setBlobUrl(objectUrl);
        } else {
          setBlobUrl(null);
          setError(
            blob.reason instanceof Error
              ? blob.reason.message
              : "Unable to load generated audio."
          );
        }
        if (diag.status === "fulfilled") {
          setDiagnostics(diag.value);
        } else {
          setDiagnostics(null);
          setDiagnosticsError(
            diag.reason instanceof Error
              ? diag.reason.message
              : "Unable to inspect stored audio."
          );
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [hasModelAudio, exerciseId, retryKey, selectedModel, token]);

  useEffect(() => {
    if (audioRef.current && blobUrl) {
      audioRef.current.load();
    }
  }, [blobUrl]);

  useEffect(() => {
    if (audioRef.current) audioRef.current.volume = volume;
  }, [volume, blobUrl]);

  const play = useCallback(async () => {
    const audio = audioRef.current;
    if (!audio) return;
    setError(null);
    if (audio.ended || (duration > 0 && audio.currentTime >= duration)) {
      audio.currentTime = 0;
    }
    try {
      await audio.play();
      setIsPlaying(true);
    } catch (err) {
      setError(
        err instanceof Error
          ? `Unable to play audio: ${err.message}`
          : "Unable to play audio. Check your device sound."
      );
    }
  }, [duration]);

  const pause = useCallback(() => {
    audioRef.current?.pause();
    setIsPlaying(false);
  }, []);

  const replay = useCallback(async () => {
    const audio = audioRef.current;
    if (!audio) return;
    audio.currentTime = 0;
    await play();
  }, [play]);

  const seek = (value: number) => {
    if (!audioRef.current) return;
    audioRef.current.currentTime = value;
    setCurrentTime(value);
  };

  const download = () => {
    if (!blobUrl) return;
    const link = document.createElement("a");
    link.href = blobUrl;
    const suffix = selectedModel
      ? `_${selectedModel.replace(/[^a-zA-Z0-9._-]+/g, "_")}`
      : "";
    link.download = `${exerciseId}${suffix}.wav`;
    document.body.appendChild(link);
    link.click();
    link.remove();
  };

  const regenerate = async () => {
    setRegenerating(true);
    setRegenerateStatus(`Queueing voice generation (${modelLabel})…`);
    setError(null);
    try {
      await apiClient.adminGenerateAudio(token, exerciseId, selectedModel);
      const deadline = Date.now() + 15 * 60 * 1000;
      while (Date.now() < deadline) {
        await new Promise((resolve) => window.setTimeout(resolve, 3000));
        if (!mountedRef.current) return;
        const item = await apiClient.adminGetExercise(token, exerciseId);
        setRegenerateStatus(`TTS status (${modelLabel}): ${item.tts_job_status ?? "queued"}`);
        if (item.tts_job_status === "completed") {
          setRegenerateStatus(`Voice regenerated (${modelLabel}).`);
          setRetryKey((key) => key + 1);
          onRegenerated?.();
          return;
        }
        if (item.tts_job_status === "failed") {
          setError(item.tts_error ?? "Voice regeneration failed.");
          return;
        }
      }
      setError("Voice regeneration timed out. Check the TTS worker logs.");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Unable to queue voice regeneration."
      );
    } finally {
      if (mountedRef.current) setRegenerating(false);
    }
  };

  const progress = duration > 0 ? Math.min(100, (currentTime / duration) * 100) : 0;

  return (
    <div className="w-full rounded-2xl border border-stone-200 bg-[#FAF8F5] p-4">
      {hasModelAudio ? (
        <>
          <audio
            ref={audioRef}
            src={blobUrl ?? undefined}
            preload="metadata"
            onLoadedMetadata={(event) => {
              const value = event.currentTarget.duration;
              setDuration(Number.isFinite(value) ? value : 0);
            }}
            onDurationChange={(event) => {
              const value = event.currentTarget.duration;
              if (Number.isFinite(value)) setDuration(value);
            }}
            onTimeUpdate={(event) => setCurrentTime(event.currentTarget.currentTime || 0)}
            onPlay={() => setIsPlaying(true)}
            onPause={() => setIsPlaying(false)}
            onEnded={() => {
              setIsPlaying(false);
              setCurrentTime(0);
            }}
            onError={() =>
              setError(
                "The browser could not decode the audio response. Try Retry Playback or Download Audio."
              )
            }
          />

          {loading && (
            <div className="mb-3 flex items-center gap-2 text-xs font-medium text-stone-500">
              <span className="h-3 w-3 animate-spin rounded-full border-2 border-stone-300 border-t-teal-700" />
              Loading authenticated audio…
            </div>
          )}

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => void (isPlaying ? pause() : play())}
              disabled={!blobUrl || loading}
              className="rounded-xl bg-teal-800 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-teal-900 disabled:cursor-not-allowed disabled:opacity-40"
            >
              {isPlaying ? "Pause" : "Play"}
            </button>
            <button
              type="button"
              onClick={() => void replay()}
              disabled={!blobUrl}
              className="rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm font-medium text-stone-700 transition hover:bg-stone-100 disabled:opacity-40"
            >
              Replay
            </button>
            <button
              type="button"
              onClick={() => setRetryKey((key) => key + 1)}
              className="rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm font-medium text-stone-700 transition hover:bg-stone-100"
            >
              Retry Playback
            </button>
            <button
              type="button"
              onClick={download}
              disabled={!blobUrl}
              className="rounded-xl border border-stone-300 bg-white px-3 py-2 text-sm font-medium text-stone-700 transition hover:bg-stone-100 disabled:opacity-40"
            >
              Download Audio
            </button>
            <button
              type="button"
              onClick={() => void regenerate()}
              disabled={regenerating}
              className="rounded-xl bg-amber-100 px-3 py-2 text-sm font-medium text-amber-900 transition hover:bg-amber-200 disabled:opacity-50"
            >
              {regenerating ? "Regenerating…" : "Regenerate Voice"}
            </button>
          </div>

          <div className="mt-3 flex items-center gap-3">
            <input
              type="range"
              min={0}
              max={duration || 0}
              step={0.01}
              value={Math.min(currentTime, duration || 0)}
              onChange={(event) => seek(Number(event.target.value))}
              aria-label="Seek audio"
              className="h-1.5 flex-1 accent-teal-800"
            />
            <span className="whitespace-nowrap font-mono text-[11px] text-stone-500">
              {formatTime(currentTime)} / {formatTime(duration)}
            </span>
          </div>

          <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-stone-200">
            <div
              className="h-full rounded-full bg-teal-700 transition-all duration-150"
              style={{ width: `${progress}%` }}
            />
          </div>

          <label className="mt-3 flex items-center gap-2 text-xs font-medium text-stone-500">
            Volume
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={volume}
              onChange={(event) => setVolume(Number(event.target.value))}
              aria-label="Volume"
              className="h-1.5 w-32 accent-teal-800"
            />
            {Math.round(volume * 100)}%
          </label>

          {regenerateStatus && (
            <p className="mt-2 text-xs font-medium text-stone-500">{regenerateStatus}</p>
          )}
          {error && (
            <p className="mt-2 text-xs font-medium text-rose-600" role="alert">
              {error}
            </p>
          )}
        </>
      ) : (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm text-amber-800">
            No generated audio yet for <span className="font-semibold">{modelLabel}</span>. Use “Generate voice” to queue synthesis.
          </p>
          <button
            type="button"
            onClick={() => void regenerate()}
            disabled={regenerating}
            className="rounded-xl bg-amber-100 px-3 py-1.5 text-xs font-medium text-amber-900 transition hover:bg-amber-200 disabled:opacity-50"
          >
            {regenerating ? "Generating…" : `Generate (${modelLabel})`}
          </button>
          {regenerateStatus && (
            <p className="w-full text-xs font-medium text-stone-500">{regenerateStatus}</p>
          )}
          {error && (
            <p className="w-full text-xs font-medium text-rose-600" role="alert">
              {error}
            </p>
          )}
        </div>
      )}

      <div className="mt-4 border-t border-stone-200 pt-3">
        <h3 className="text-xs font-semibold uppercase tracking-wide text-stone-500">
          Audio diagnostics
        </h3>
        {diagnosticsError && (
          <p className="mt-1 text-xs text-rose-600">{diagnosticsError}</p>
        )}
        <dl className="mt-2 grid grid-cols-2 gap-x-4 gap-y-1 text-xs sm:grid-cols-3">
          <div><dt className="text-stone-500">Model</dt><dd className="font-medium text-stone-800">{valueText(diagnostics?.model_name)}</dd></div>
          <div><dt className="text-stone-500">Generation</dt><dd className="font-medium text-stone-800">{valueText(diagnostics?.generation_status)}</dd></div>
          <div><dt className="text-stone-500">Generation time</dt><dd className="font-medium text-stone-800">{diagnostics?.generation_seconds != null ? `${diagnostics.generation_seconds.toFixed(1)} s` : "—"}</dd></div>
          <div><dt className="text-stone-500">Duration</dt><dd className="font-medium text-stone-800">{diagnostics?.duration != null ? `${diagnostics.duration.toFixed(3)} s` : "—"}</dd></div>
          <div><dt className="text-stone-500">File size</dt><dd className="font-medium text-stone-800">{formatBytes(diagnostics?.file_size ?? null)}</dd></div>
          <div><dt className="text-stone-500">Sample rate</dt><dd className="font-medium text-stone-800">{diagnostics?.sample_rate ? `${diagnostics.sample_rate} Hz` : "—"}</dd></div>
          <div><dt className="text-stone-500">Format</dt><dd className="font-medium text-stone-800">{valueText(diagnostics?.audio_format)}</dd></div>
          <div><dt className="text-stone-500">Storage</dt><dd className="font-medium text-stone-800">{diagnostics ? (diagnostics.storage_available ? "available" : "unavailable") : "—"}</dd></div>
          <div><dt className="text-stone-500">Validation</dt><dd className={`font-medium ${diagnostics?.validation_status === "valid" ? "text-teal-700" : "text-rose-600"}`}>{valueText(diagnostics?.validation_status)}</dd></div>
          <div><dt className="text-stone-500">Peak</dt><dd className="font-medium text-stone-800">{diagnostics?.peak_amplitude != null ? diagnostics.peak_amplitude.toFixed(4) : "—"}</dd></div>
          <div><dt className="text-stone-500">RMS</dt><dd className="font-medium text-stone-800">{diagnostics?.rms_energy != null ? diagnostics.rms_energy.toFixed(5) : "—"}</dd></div>
          <div><dt className="text-stone-500">Silent</dt><dd className="font-medium text-stone-800">{diagnostics?.is_silent == null ? "—" : diagnostics.is_silent ? "yes" : "no"}</dd></div>
        </dl>
        {diagnostics && diagnostics.validation_issues.length > 0 && (
          <p className="mt-2 text-xs text-rose-600">
            Issues: {diagnostics.validation_issues.join(", ")}
          </p>
        )}
        {diagnostics?.storage_error && (
          <p className="mt-1 text-xs text-amber-700">Storage: {diagnostics.storage_error}</p>
        )}
      </div>
    </div>
  );
}
