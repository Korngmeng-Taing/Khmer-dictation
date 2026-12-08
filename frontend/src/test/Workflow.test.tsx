import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import App from "../App";
import { SESSION_STORAGE_KEY } from "../context/SessionContext";

describe("Dictation & Progress Workflow", () => {
  beforeEach(() => {
    localStorage.clear();
    localStorage.setItem(
      SESSION_STORAGE_KEY,
      "22222222-2222-4222-8222-222222222222"
    );
    vi.restoreAllMocks();
  });

  it("hides reference answer before submit and displays Khmer diff feedback after submit", async () => {
    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/sessions/22222222-2222-4222-8222-222222222222")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              session_id: "22222222-2222-4222-8222-222222222222",
              created_at: "2026-12-06T00:00:00Z",
              last_active_at: "2026-12-06T00:00:00Z",
              is_authenticated: false,
              privacy_notice: "Anonymous",
            }),
            { status: 200 }
          )
        );
      }
      if (url.endsWith("/api/exercises/ex_1")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "ex_1",
              exercise_type: "sentence",
              difficulty: "beginner",
              category: "sentences",
              category_display_name: "Sentences",
              audio_url: "/api/audio/ex_1",
              audio_available: true,
              duration: 2.1,
              source_dataset: "custom_curated_csv",
              topic: null,
              subtopic: null,
            }),
            { status: 200 }
          )
        );
      }
      if (url.endsWith("/api/dictation/submit")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              attempt_id: "att_1",
              session_id: "22222222-2222-4222-8222-222222222222",
              exercise_id: "ex_1",
              exercise_type: "sentence",
              difficulty: "beginner",
              category: "sentences",
              reference_text: "សួស្តី។",
              submitted_answer: "សួស្តី",
              normalized_reference: "សួស្តី។",
              normalized_answer: "សួស្តី",
              reference_length: 7,
              substitutions: 0,
              deletions: 1,
              insertions: 0,
              cer: 14.29,
              accuracy: 85.71,
              error_details: {
                comparison_unit: "unicode_code_point",
                correct_count: 6,
                correct_characters: [],
                incorrect_characters: [],
                missing_characters: [
                  { expected: "។", expected_label: "។", ref_index: 6 },
                ],
                additional_characters: [],
                alignment: [
                  { op: "equal", ref_char: "ស", ans_char: "ស", ref_index: 0, ans_index: 0 },
                  { op: "delete", ref_char: "។", ans_char: null, ref_index: 6, ans_index: null },
                ],
                grapheme_summary: {
                  reference_graphemes: 3,
                  answer_graphemes: 2,
                  grapheme_cer: 33.33,
                  grapheme_accuracy: 66.67,
                },
              },
              meaning: "Hello.",
              submitted_at: "2026-12-06T00:05:00Z",
            }),
            { status: 201 }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter initialEntries={["/practice/ex_1"]}>
        <App />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Khmer Sentence/i)).toBeInTheDocument();
    });

    expect(screen.queryByText("សួស្តី។")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Play Audio/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Replay/i })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "0.75x" }));
    const audioEl = document.querySelector("audio") as HTMLAudioElement;
    expect(audioEl.playbackRate).toBe(0.75);
    fireEvent.click(screen.getByRole("button", { name: "1.25x" }));
    expect(audioEl.playbackRate).toBe(1.25);

    const textarea = screen.getByLabelText(/Type what you hear in Khmer/i);
    fireEvent.change(textarea, { target: { value: "សួស្តី" } });
    fireEvent.click(screen.getByRole("button", { name: /Submit Answer/i }));

    await waitFor(() => {
      expect(screen.getByText(/Sentence Result/i)).toBeInTheDocument();
      expect(screen.getByText("85.7%")).toBeInTheDocument();
      expect(screen.getByText("សួស្តី។")).toBeInTheDocument();
      expect(screen.queryByText("Hello.")).not.toBeInTheDocument();
      expect(
        screen.getByRole("heading", { name: /Missing \(1\)/i })
      ).toBeInTheDocument();
    });
  });

  it("renders unified Progress & History page without category clutter", async () => {
    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/sessions/22222222-2222-4222-8222-222222222222")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              session_id: "22222222-2222-4222-8222-222222222222",
              created_at: "2026-12-06T00:00:00Z",
              last_active_at: "2026-12-06T00:00:00Z",
              is_authenticated: false,
              privacy_notice: "Anonymous",
            }),
            { status: 200 }
          )
        );
      }
      if (url.includes("/dashboard")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              session_id: "22222222-2222-4222-8222-222222222222",
              total_attempts: 2,
              completed_exercises: 2,
              average_accuracy: 92.5,
              highest_accuracy: 100.0,
              accuracy_by_difficulty: [
                { difficulty: "beginner", attempts: 2, average_accuracy: 92.5 },
              ],
              accuracy_by_category: [],
              recent_attempts: [],
              activity_over_time: [
                {
                  attempt_id: "a1",
                  submitted_at: "2026-12-06T00:01:00Z",
                  accuracy: 85.0,
                  cer: 15.0,
                  difficulty: "beginner",
                  category: "sentences",
                },
                {
                  attempt_id: "a2",
                  submitted_at: "2026-12-06T00:02:00Z",
                  accuracy: 100.0,
                  cer: 0.0,
                  difficulty: "beginner",
                  category: "sentences",
                },
              ],
            }),
            { status: 200 }
          )
        );
      }
      if (url.includes("/history")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              items: [
                {
                  attempt_id: "a2",
                  exercise_id: "ex_1",
                  exercise_type: "sentence",
                  difficulty: "beginner",
                  category_display_name: "Sentences",
                  submitted_answer: "សួស្តី។",
                  accuracy: 100.0,
                  cer: 0.0,
                  submitted_at: "2026-12-06T00:02:00Z",
                },
              ],
              total: 1,
              page: 1,
              page_size: 10,
            }),
            { status: 200 }
          )
        );
      }
      if (url.includes("/api/exercises")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              items: [],
              total: 60,
              page: 1,
              page_size: 1,
              total_pages: 60,
            }),
            { status: 200 }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter initialEntries={["/progress"]}>
        <App />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Progress & History/i)).toBeInTheDocument();
      expect(screen.getAllByText("92.5%").length).toBeGreaterThanOrEqual(1);
      expect(
        screen.getByRole("img", { name: /Accuracy over time chart/i })
      ).toBeInTheDocument();
      expect(screen.getByText("សួស្តី។")).toBeInTheDocument();
      expect(screen.queryByText("Hello.")).not.toBeInTheDocument();
      expect(
        screen.queryByText(/Performance by Category/i)
      ).not.toBeInTheDocument();
    });
  });

  it("toggles vocabulary definition hint when user requests a hint", async () => {
    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/exercises/vocab_1")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "vocab_1",
              exercise_type: "vocabulary",
              difficulty: "beginner",
              category: "vocabulary",
              category_display_name: "Vocabulary",
              audio_url: "/api/audio/vocab_1",
              audio_available: true,
              duration: 2.0,
              source_dataset: "custom_curated_csv",
              topic: null,
              subtopic: null,
              definition:
                "សារធាតុរាវថ្លាគ្មានពណ៌សម្រាប់ផឹក និងប្រើប្រាស់ប្រចាំថ្ងៃ",
            }),
            { status: 200 }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter initialEntries={["/practice/vocab_1"]}>
        <App />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Khmer Vocabulary/i)).toBeInTheDocument();
    });

    const khmerHint =
      "សារធាតុរាវថ្លាគ្មានពណ៌សម្រាប់ផឹក និងប្រើប្រាស់ប្រចាំថ្ងៃ";
    expect(screen.queryByText(khmerHint)).not.toBeInTheDocument();
    const hintBtn = screen.getByRole("button", { name: /Show definition hint/i });
    fireEvent.click(hintBtn);
    expect(screen.getByText(khmerHint)).toBeInTheDocument();
    expect(screen.queryByText("ទឹក")).not.toBeInTheDocument();
  });

  it("toggles sentence word hint when user requests a hint", async () => {
    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/exercises/sent_1")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              id: "sent_1",
              exercise_type: "sentence",
              difficulty: "beginner",
              category: "sentences",
              category_display_name: "Sentences",
              audio_url: "/api/audio/sent_1",
              audio_available: true,
              duration: 3.1,
              source_dataset: "custom_curated_csv",
              topic: null,
              subtopic: null,
              definition: "3 words: ខ___  ទ___  ស___ ។",
            }),
            { status: 200 }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter initialEntries={["/practice/sent_1"]}>
        <App />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Khmer Sentence/i)).toBeInTheDocument();
    });

    const sentenceHint = /3 words: ខ___\s+ទ___\s+ស___ ។/;
    expect(screen.queryByText(sentenceHint)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Show word hint/i }));
    expect(screen.getByText(sentenceHint)).toBeInTheDocument();
    expect(screen.queryByText("ខ្ញុំទៅសាលារៀន។")).not.toBeInTheDocument();
  });

  it("lets students draw Khmer handwriting and supports multi-line OCR", async () => {
    vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(null);
    vi.spyOn(HTMLCanvasElement.prototype, "toDataURL").mockReturnValue(
      "data:image/png;base64,ZmFrZQ=="
    );

    const fetchMock = vi
      .fn()
      .mockImplementation((input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        if (url.endsWith("/api/exercises/vocab_hw")) {
          return Promise.resolve(
            new Response(
              JSON.stringify({
                id: "vocab_hw",
                exercise_type: "vocabulary",
                difficulty: "beginner",
                category: "vocabulary",
                category_display_name: "Vocabulary",
                audio_url: "/api/audio/vocab_hw",
                audio_available: true,
                duration: 2.0,
                source_dataset: "custom_curated_csv",
                topic: null,
                subtopic: null,
                definition: "សារធាតុរាវថ្លា",
              }),
              { status: 200 }
            )
          );
        }
        if (url.endsWith("/api/dictation/recognize-handwriting")) {
          const parsed = JSON.parse(String(init?.body || "{}"));
          if (parsed.multi_line) {
            const joined =
              parsed.join_mode === "space" ? "ថ្ងៃនេះ ល្អ។" : "ថ្ងៃនេះល្អ។";
            return Promise.resolve(
              new Response(
                JSON.stringify({
                  text: joined,
                  line_count: 2,
                  lines: ["ថ្ងៃនេះ", "ល្អ។"],
                  model_id: "mengheang/khmer-handwritten-ocr",
                }),
                { status: 200 }
              )
            );
          }
          return Promise.resolve(
            new Response(
              JSON.stringify({
                text: "ទឹក",
                line_count: 1,
                lines: ["ទឹក"],
                model_id: "mengheang/khmer-handwritten-ocr",
              }),
              { status: 200 }
            )
          );
        }
        return Promise.resolve(new Response("{}", { status: 200 }));
      });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter initialEntries={["/practice/vocab_hw"]}>
        <App />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText(/Khmer Vocabulary/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Write by Hand/i }));
    const canvas = screen.getByLabelText(/Khmer handwriting canvas/i);

    fireEvent.pointerDown(canvas, { clientX: 20, clientY: 30, pointerId: 1 });
    fireEvent.pointerMove(canvas, { clientX: 60, clientY: 30, pointerId: 1 });
    fireEvent.pointerUp(canvas, { clientX: 60, clientY: 30, pointerId: 1 });

    fireEvent.click(
      screen.getByRole("button", { name: /Recognize Handwriting/i })
    );

    await waitFor(() => {
      const box = screen.getByPlaceholderText(
        /Type Khmer Unicode here/i
      ) as HTMLTextAreaElement;
      expect(box.value).toBe("ទឹក");
      expect(screen.getByText(/Detected 1 line/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Multi-Line/i }));
    await waitFor(() => {
      expect(
        screen.getByRole("button", { name: /Multi-Line/i })
      ).toHaveAttribute("aria-pressed", "true");
    });
    fireEvent.click(
      screen.getByRole("button", { name: /Recognize Handwriting/i })
    );

    await waitFor(() => {
      const box = screen.getByPlaceholderText(
        /Type Khmer Unicode here/i
      ) as HTMLTextAreaElement;
      expect(box.value).toBe("ថ្ងៃនេះល្អ។");
      expect(screen.getByText(/Detected 2 lines/i)).toBeInTheDocument();
    });

    // Dynamic row addition, space-per-line join mode, eraser toggle, stylus guard, and Undo/Redo
    fireEvent.click(screen.getByRole("button", { name: /\+ Row/i }));
    expect(canvas).toHaveAttribute("height", String(4 * 226));

    fireEvent.click(screen.getByRole("button", { name: /Space\/Line/i }));
    fireEvent.click(
      screen.getByRole("button", { name: /Recognize Handwriting/i })
    );
    await waitFor(() => {
      const box = screen.getByPlaceholderText(
        /Type Khmer Unicode here/i
      ) as HTMLTextAreaElement;
      expect(box.value).toBe("ថ្ងៃនេះ ល្អ។");
    });

    fireEvent.click(screen.getByRole("button", { name: /Undo/i }));
    expect(
      screen.getByRole("button", { name: /Recognize Handwriting/i })
    ).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: /Redo/i }));
    expect(
      screen.getByRole("button", { name: /Recognize Handwriting/i })
    ).toBeEnabled();

    fireEvent.click(screen.getByRole("button", { name: /Eraser/i }));
    expect(
      screen.getByRole("button", { name: /Eraser/i })
    ).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(screen.getByRole("button", { name: /Stylus Only/i }));
    expect(
      screen.getByRole("button", { name: /Stylus Only/i })
    ).toHaveAttribute("aria-pressed", "true");
  });
});
