import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import App from "../App";
import { SESSION_STORAGE_KEY } from "../context/SessionContext";

describe("Home Practice Hub", () => {
  beforeEach(() => {
    localStorage.clear();
    vi.restoreAllMocks();
  });

  it("opens directly into Practice Hub, auto-creates anonymous session, and switches EN/KM UI", async () => {
    const fetchMock = vi.fn().mockImplementation((input: RequestInfo | URL) => {
      const url = String(input);
      if (url.endsWith("/api/sessions")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              session_id: "11111111-1111-4111-8111-111111111111",
              created_at: "2026-12-06T00:00:00Z",
              last_active_at: "2026-12-06T00:00:00Z",
              is_authenticated: false,
              privacy_notice: "Anonymous browser session",
            }),
            { status: 201 }
          )
        );
      }
      if (url.includes("/dashboard")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              session_id: "11111111-1111-4111-8111-111111111111",
              total_attempts: 0,
              completed_exercises: 0,
              average_accuracy: 0,
              highest_accuracy: 0,
              accuracy_by_difficulty: [],
              accuracy_by_category: [],
              recent_attempts: [],
              activity_over_time: [],
            }),
            { status: 200 }
          )
        );
      }
      if (url.includes("/api/exercises")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              items: [
                {
                  id: "cust_1",
                  exercise_type: "vocabulary",
                  difficulty: "beginner",
                  category: "vocabulary",
                  category_display_name: "Vocabulary",
                  audio_url: "/api/audio/cust_1",
                  audio_available: true,
                  duration: 2.1,
                  source_dataset: "custom_curated_csv",
                  topic: null,
                  subtopic: null,
                },
              ],
              total: 1,
              page: 1,
              page_size: 12,
              total_pages: 1,
            }),
            { status: 200 }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });
    vi.stubGlobal("fetch", fetchMock);

    render(
      <MemoryRouter initialEntries={["/"]}>
        <App />
      </MemoryRouter>
    );

    await waitFor(() => {
      expect(screen.getByText("Khmer Dictation Studio")).toBeInTheDocument();
      expect(
        screen.getByRole("button", { name: /Quick Random Practice/i })
      ).toBeInTheDocument();
      expect(localStorage.getItem(SESSION_STORAGE_KEY)).toBe(
        "11111111-1111-4111-8111-111111111111"
      );
    });

    expect(screen.queryByText(/log\s*in/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/sign\s*up/i)).not.toBeInTheDocument();
    expect(
      screen.queryByLabelText(/Audio Ready Only/i)
    ).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "ខ្មែរ" }));
    expect(
      screen.getByText("ហាត់ស្តាប់ និងសរសេរតាមអានភាសាខ្មែរ")
    ).toBeInTheDocument();
  });
});
