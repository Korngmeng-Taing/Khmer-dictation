import { useEffect, useRef, useState } from "react";
import { buildApiUrl } from "../api/client";
import { useUiLang } from "../context/LanguageContext";

interface AudioPlayerProps {
  audioUrl: string | null;
  audioAvailable: boolean;
}

const SPEED_OPTIONS = [0.5, 0.75, 1, 1.25, 1.5] as const;

function formatSec(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) return "0:00";
  const m = Math.floor(seconds / 60);
  const s = Math.floor(seconds % 60);
  return `${m}:${String(s).padStart(2, "0")}`;
}

export function AudioPlayer({ audioUrl, audioAvailable }: AudioPlayerProps) {
  const { lang } = useUiLang();
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [playCount, setPlayCount] = useState(0);
  const [playbackRate, setPlaybackRate] = useState<number>(1);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const resolvedUrl = audioUrl ? buildApiUrl(audioUrl) : null;

  useEffect(() => {
    setIsPlaying(false);
    setPlayCount(0);
    setCurrentTime(0);
    setDuration(0);
    setError(null);
  }, [resolvedUrl]);

  useEffect(() => {
    if (audioRef.current) {
      audioRef.current.playbackRate = playbackRate;
    }
  }, [playbackRate, resolvedUrl]);

  const handlePlay = async () => {
    if (!audioRef.current) return;
    setError(null);
    audioRef.current.playbackRate = playbackRate;
    try {
      await audioRef.current.play();
      setIsPlaying(true);
      setPlayCount((c) => c + 1);
    } catch {
      setError(
        lang === "km"
          ? "មិនអាចចាក់សំឡេងបានទេ។"
          : "Unable to play audio. Check your device sound."
      );
    }
  };

  const handlePause = () => {
    if (!audioRef.current) return;
    audioRef.current.pause();
    setIsPlaying(false);
  };

  const handleReplay = async () => {
    if (!audioRef.current) return;
    setError(null);
    audioRef.current.currentTime = 0;
    audioRef.current.playbackRate = playbackRate;
    try {
      await audioRef.current.play();
      setIsPlaying(true);
      setPlayCount((c) => c + 1);
    } catch {
      setError(
        lang === "km" ? "មិនអាចចាក់ឡើងវិញបានទេ។" : "Unable to replay audio."
      );
    }
  };

  if (!audioAvailable || !resolvedUrl) {
    return (
      <div
        className={`rounded-2xl border border-amber-200 bg-amber-50 p-4 text-sm text-amber-800 ${
          lang === "km" ? "font-khmer" : ""
        }`}
      >
        {lang === "km"
          ? "លំហាត់នេះមិនទាន់មានសំឡេងនៅឡើយទេ។"
          : "Audio is not available for this exercise yet."}
      </div>
    );
  }

  const progressPct =
    duration > 0 ? Math.min(100, (currentTime / duration) * 100) : 0;

  return (
    <div className="rounded-2xl border border-stone-200/90 bg-[#FAF8F5] p-5">
      <audio
        ref={audioRef}
        src={resolvedUrl}
        preload="metadata"
        onLoadedMetadata={(e) => setDuration(e.currentTarget.duration || 0)}
        onTimeUpdate={(e) => setCurrentTime(e.currentTarget.currentTime || 0)}
        onPlay={() => setIsPlaying(true)}
        onPause={() => setIsPlaying(false)}
        onEnded={() => {
          setIsPlaying(false);
          setCurrentTime(0);
        }}
        onError={() => {
          setIsPlaying(false);
          setError(
            lang === "km"
              ? "មិនអាចផ្ទុកឯកសារសំឡេងបានទេ។"
              : "Audio file could not be loaded."
          );
        }}
      />

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          {isPlaying ? (
            <button
              type="button"
              onClick={handlePause}
              className={`rounded-xl border border-stone-300 bg-white px-5 py-2.5 text-sm font-semibold text-stone-800 shadow-sm transition hover:bg-stone-100 ${
                lang === "km" ? "font-khmer" : ""
              }`}
            >
              {lang === "km" ? "ផ្អាក" : "Pause"}
            </button>
          ) : (
            <button
              type="button"
              onClick={handlePlay}
              className={`rounded-xl bg-teal-800 px-5 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-teal-900 ${
                lang === "km" ? "font-khmer" : ""
              }`}
            >
              {lang === "km" ? "ចាក់សំឡេង" : "Play Audio"}
            </button>
          )}
          <button
            type="button"
            onClick={handleReplay}
            className={`rounded-xl border border-stone-300 bg-white px-4 py-2.5 text-sm font-medium text-stone-700 transition hover:bg-stone-100 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {lang === "km" ? "ស្តាប់ម្តងទៀត" : "Replay"}
          </button>
        </div>

        <span
          className={`text-xs font-medium text-stone-500 ${
            lang === "km" ? "font-khmer" : ""
          }`}
        >
          {lang === "km" ? `បានចាក់ ${playCount} ដង` : `Played ${playCount}×`}
        </span>
      </div>

      {/* Progress Track */}
      <div className="mt-4 flex items-center gap-3">
        <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-stone-200">
          <div
            className="h-full rounded-full bg-teal-700 transition-all duration-150"
            style={{ width: `${progressPct}%` }}
          />
        </div>
        <span className="font-mono text-[11px] text-stone-500">
          {formatSec(currentTime)} / {formatSec(duration)}
        </span>
      </div>

      {/* Speed Controls */}
      <div
        className="mt-4 flex flex-wrap items-center gap-1.5 border-t border-stone-200/70 pt-3"
        role="group"
        aria-label={lang === "km" ? "ល្បឿនសំឡេង" : "Playback speed"}
      >
        <span
          className={`mr-1 text-xs font-medium text-stone-500 ${
            lang === "km" ? "font-khmer" : ""
          }`}
        >
          {lang === "km" ? "ល្បឿន" : "Speed"}
        </span>
        {SPEED_OPTIONS.map((rate) => {
          const active = playbackRate === rate;
          return (
            <button
              key={rate}
              type="button"
              onClick={() => setPlaybackRate(rate)}
              aria-pressed={active}
              className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition ${
                active
                  ? "bg-teal-800 text-white shadow-sm"
                  : "border border-stone-200 bg-white text-stone-600 hover:bg-stone-100"
              }`}
            >
              {rate}x
            </button>
          );
        })}
      </div>

      {error && (
        <p className="mt-3 text-xs font-medium text-rose-600" role="alert">
          {error}
        </p>
      )}
    </div>
  );
}
