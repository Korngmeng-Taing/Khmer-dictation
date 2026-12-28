import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { apiClient } from "../api/client";
import AdminPage from "../pages/AdminPage";

describe("AdminPage voice model selection", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    sessionStorage.setItem("khmerdictation_admin_token", "secret-token");
    URL.createObjectURL = vi.fn(() => "blob:mock-audio");
    URL.revokeObjectURL = vi.fn();
  });

  it("lets admin pick a TTS model and queues generation for that model", async () => {
    vi.spyOn(apiClient, "getTtsModels").mockResolvedValue([
      {
        id: "openbmb/VoxCPM2",
        label: "VoxCPM2 (Default)",
        backend: "voxcpm2",
        is_default: true,
      },
      {
        id: "mms-khm-6753",
        label: "MMS (mms-khm-6753)",
        backend: "mms",
        is_default: false,
      },
    ]);

    vi.spyOn(apiClient, "adminListExercises").mockResolvedValue([
      {
        id: "ex_1",
        exercise_type: "vocabulary",
        reference_text: "សួស្តី",
        difficulty: "beginner",
        category: "general",
        category_display_name: "General",
        meaning: "Hello",
        review_status: "approved",
        is_active: true,
        audio_status: "generated",
        audio_url: "/api/admin/exercises/ex_1/audio",
        audio_duration: 1.5,
        audio_sample_rate: 44100,
        audio_format: "wav",
        model_name: "openbmb/VoxCPM2",
        tts_job_id: "tts_1",
        tts_job_status: "completed",
        tts_started_at: null,
        tts_completed_at: null,
        tts_generation_seconds: 1.2,
        tts_error: null,
        available_models: ["openbmb/VoxCPM2"],
      },
    ]);

    vi.spyOn(apiClient, "adminGetAudio").mockResolvedValue(
      new Blob(["wav"], { type: "audio/wav" })
    );
    vi.spyOn(apiClient, "adminGetAudioDiagnostics").mockResolvedValue({
      exercise_id: "ex_1",
      audio_status: "generated",
      model_name: "openbmb/VoxCPM2",
      generation_status: "completed",
      generation_started_at: null,
      generation_completed_at: null,
      generation_seconds: 1.2,
      storage_location: "s3://khmer-audio/generated/ex_1.wav",
      storage_available: true,
      storage_error: null,
      file_size: 1024,
      duration: 1.5,
      sample_rate: 44100,
      channels: 1,
      audio_format: "wav",
      validation_status: "valid",
      validation_issues: [],
      peak_amplitude: 0.8,
      rms_energy: 0.1,
      is_silent: false,
    });

    const generateSpy = vi
      .spyOn(apiClient, "adminGenerateAudio")
      .mockResolvedValue({ id: "tts_2", status: "queued" });

    render(<AdminPage />);

    const rowSelect = await screen.findByLabelText("Voice model for ex_1");
    fireEvent.change(rowSelect, { target: { value: "mms-khm-6753" } });

    const generateBtn = screen.getByRole("button", { name: "Generate voice" });
    fireEvent.click(generateBtn);

    await waitFor(() => {
      expect(generateSpy).toHaveBeenCalledWith(
        "secret-token",
        "ex_1",
        "mms-khm-6753"
      );
    });
  });
});
