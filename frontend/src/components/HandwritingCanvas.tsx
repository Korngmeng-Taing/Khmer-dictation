import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type PointerEvent,
} from "react";
import { apiClient } from "../api/client";
import { useUiLang } from "../context/LanguageContext";
import type { ExerciseType } from "../types/api";

interface Point {
  x: number;
  y: number;
}

interface Stroke {
  width: number;
  points: Point[];
}

type JoinMode = "auto" | "space";
type DrawTool = "pen" | "eraser";

interface HandwritingCanvasProps {
  exerciseType: ExerciseType;
  exerciseId?: string;
  disabled?: boolean;
  hasExistingAnswer: boolean;
  onRecognized: (
    text: string,
    mode: "replace" | "append",
    joinMode: "auto" | "space"
  ) => void;
}

interface RowImageEntry {
  rowIndex: number;
  sig: string;
  dataUrl: string;
}

const PEN_WIDTHS = [5, 7, 11] as const;
const DEFAULT_MULTI_ROWS = 3;
const MAX_MULTI_ROWS = 6;
const ROW_PIXEL_HEIGHT = 226;

function drawStrokesOnContext(ctx: CanvasRenderingContext2D, list: Stroke[]) {
  ctx.strokeStyle = "#111827";
  ctx.lineCap = "round";
  ctx.lineJoin = "round";

  for (const stroke of list) {
    if (stroke.points.length === 0) continue;
    ctx.lineWidth = stroke.width;
    ctx.beginPath();
    const pts = stroke.points;
    if (pts.length === 1) {
      ctx.fillStyle = "#111827";
      ctx.arc(pts[0].x, pts[0].y, stroke.width / 2, 0, Math.PI * 2);
      ctx.fill();
      continue;
    }
    ctx.moveTo(pts[0].x, pts[0].y);
    for (let i = 1; i < pts.length - 1; i++) {
      const midX = (pts[i].x + pts[i + 1].x) / 2;
      const midY = (pts[i].y + pts[i + 1].y) / 2;
      ctx.quadraticCurveTo(pts[i].x, pts[i].y, midX, midY);
    }
    ctx.lineTo(pts[pts.length - 1].x, pts[pts.length - 1].y);
    ctx.stroke();
  }
}

function getStrokeBounds(stroke: Stroke) {
  let minX = Infinity;
  let maxX = -Infinity;
  let minY = Infinity;
  let maxY = -Infinity;
  for (const p of stroke.points) {
    if (!Number.isFinite(p.x) || !Number.isFinite(p.y)) continue;
    if (p.x < minX) minX = p.x;
    if (p.x > maxX) maxX = p.x;
    if (p.y < minY) minY = p.y;
    if (p.y > maxY) maxY = p.y;
  }
  if (!Number.isFinite(minX) || !Number.isFinite(minY)) {
    return {
      minX: 0,
      maxX: 0,
      minY: 0,
      maxY: 0,
      width: 0,
      height: 0,
      cy: 0,
    };
  }
  return {
    minX,
    maxX,
    minY,
    maxY,
    width: maxX - minX,
    height: maxY - minY,
    cy: (minY + maxY) / 2,
  };
}

function distPointToSegment(p: Point, a: Point, b: Point): number {
  const dx = b.x - a.x;
  const dy = b.y - a.y;
  const lenSq = dx * dx + dy * dy;
  if (lenSq === 0) {
    return Math.hypot(p.x - a.x, p.y - a.y);
  }
  const t = Math.max(0, Math.min(1, ((p.x - a.x) * dx + (p.y - a.y) * dy) / lenSq));
  const projX = a.x + t * dx;
  const projY = a.y + t * dy;
  return Math.hypot(p.x - projX, p.y - projY);
}

function isPointNearStroke(p: Point, stroke: Stroke, threshold: number): boolean {
  const b = getStrokeBounds(stroke);
  if (
    p.x < b.minX - threshold ||
    p.x > b.maxX + threshold ||
    p.y < b.minY - threshold ||
    p.y > b.maxY + threshold
  ) {
    return false;
  }
  const pts = stroke.points;
  if (pts.length === 1) {
    return Math.hypot(p.x - pts[0].x, p.y - pts[0].y) <= threshold;
  }
  for (let i = 0; i < pts.length - 1; i++) {
    if (distPointToSegment(p, pts[i], pts[i + 1]) <= threshold) {
      return true;
    }
  }
  return false;
}

function assignStrokesToRows(
  strokes: Stroke[],
  rowCount: number,
  canvasHeight: number
): number[] {
  const safeRows = Math.max(1, rowCount);
  const rowH = canvasHeight / safeRows;
  const toRowIdx = (cy: number) =>
    Number.isFinite(cy)
      ? Math.min(safeRows - 1, Math.max(0, Math.floor(cy / rowH)))
      : 0;

  const meta = strokes.map((s) => ({ stroke: s, ...getStrokeBounds(s) }));
  const assignedRows = new Array<number>(meta.length).fill(0);
  const bodyIndices: number[] = [];

  meta.forEach((m, idx) => {
    const isSmallOrSubscript = m.height < 42 && m.width < 68;
    if (!isSmallOrSubscript) {
      assignedRows[idx] = toRowIdx(m.cy);
      bodyIndices.push(idx);
    }
  });

  // Snap small vowels, diacritics, and subscripts to horizontally overlapping consonant rows
  meta.forEach((m, idx) => {
    const isSmallOrSubscript = m.height < 42 && m.width < 68;
    if (!isSmallOrSubscript) return;
    let bestRow = toRowIdx(m.cy);
    let bestDist = Infinity;
    for (const bIdx of bodyIndices) {
      const b = meta[bIdx];
      const overlapsX = m.maxX >= b.minX - 50 && m.minX <= b.maxX + 50;
      if (!overlapsX) continue;
      const dist = Math.abs(m.cy - b.cy);
      if (dist < bestDist && dist < rowH * 0.95) {
        bestDist = dist;
        bestRow = assignedRows[bIdx];
      }
    }
    assignedRows[idx] = bestRow;
  });

  return assignedRows;
}

function buildRowSignature(rowStrokes: Stroke[]): string {
  return rowStrokes
    .map((s) => {
      const first = s.points[0];
      const last = s.points[s.points.length - 1];
      return `${s.width}:${s.points.length}:${Math.round(first?.x ?? 0)},${Math.round(first?.y ?? 0)}->${Math.round(last?.x ?? 0)},${Math.round(last?.y ?? 0)}`;
    })
    .join("|");
}

function renderRowEntries(
  strokes: Stroke[],
  rowCount: number,
  canvasWidth: number,
  canvasHeight: number
): RowImageEntry[] {
  const validStrokes = strokes.filter((s) => s.points.length > 0);
  if (validStrokes.length === 0) return [];

  const assigned = assignStrokesToRows(validStrokes, rowCount, canvasHeight);
  const rows: Stroke[][] = Array.from({ length: rowCount }, () => []);
  validStrokes.forEach((s, idx) => {
    const rowIdx = assigned[idx];
    if (rowIdx >= 0 && rowIdx < rows.length) {
      rows[rowIdx].push(s);
    }
  });

  const entries: RowImageEntry[] = [];
  const pad = 28;
  for (let rowIndex = 0; rowIndex < rows.length; rowIndex++) {
    const rowStrokes = rows[rowIndex];
    if (rowStrokes.length === 0) continue;

    let minX = canvasWidth;
    let maxX = 0;
    let minY = canvasHeight;
    let maxY = 0;
    for (const s of rowStrokes) {
      const b = getStrokeBounds(s);
      minX = Math.min(minX, b.minX - s.width);
      maxX = Math.max(maxX, b.maxX + s.width);
      minY = Math.min(minY, b.minY - s.width);
      maxY = Math.max(maxY, b.maxY + s.width);
    }
    const x0 = Math.max(0, Math.floor(minX - pad));
    const y0 = Math.max(0, Math.floor(minY - pad));
    const x1 = Math.min(canvasWidth, Math.ceil(maxX + pad));
    const y1 = Math.min(canvasHeight, Math.ceil(maxY + pad));
    const w = Math.max(32, x1 - x0);
    const h = Math.max(32, y1 - y0);

    const offscreen = document.createElement("canvas");
    offscreen.width = w;
    offscreen.height = h;
    const octx = offscreen.getContext("2d");
    if (!octx) return [];
    octx.fillStyle = "#ffffff";
    octx.fillRect(0, 0, w, h);
    octx.save();
    octx.translate(-x0, -y0);
    drawStrokesOnContext(octx, rowStrokes);
    octx.restore();

    entries.push({
      rowIndex,
      sig: buildRowSignature(rowStrokes),
      dataUrl: offscreen.toDataURL("image/png"),
    });
  }
  return entries;
}

function isKhmerChar(ch: string): boolean {
  const code = ch.charCodeAt(0);
  return (code >= 0x1780 && code <= 0x17ff) || (code >= 0x19e0 && code <= 0x19ff);
}

function joinKhmerLinesLocal(lines: string[], joinMode: JoinMode): string {
  const cleaned = lines.map((ln) => ln.trim()).filter(Boolean);
  if (cleaned.length === 0) return "";
  if (joinMode === "space") return cleaned.join(" ");
  let out = cleaned[0];
  for (let i = 1; i < cleaned.length; i++) {
    const nxt = cleaned[i];
    const prevCh = out[out.length - 1];
    const nextCh = nxt[0];
    if ("។៕?!.,;:".includes(nextCh)) {
      out += nxt;
    } else if (
      isKhmerChar(prevCh) &&
      prevCh !== "។" &&
      prevCh !== "៕" &&
      isKhmerChar(nextCh)
    ) {
      out += nxt;
    } else {
      out += ` ${nxt}`;
    }
  }
  return out;
}

export function HandwritingCanvas({
  exerciseType,
  exerciseId,
  disabled = false,
  hasExistingAnswer,
  onRecognized,
}: HandwritingCanvasProps) {
  const { lang } = useUiLang();
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const activeStrokeRef = useRef<Stroke | null>(null);
  const activePointerIdRef = useRef<number | null>(null);
  const eraseSnapshotRef = useRef<Stroke[] | null>(null);
  const erasedChangedRef = useRef(false);
  const rowCacheRef = useRef<Map<string, string>>(new Map());
  const isDrawingRef = useRef(false);

  const [strokes, setStrokes] = useState<Stroke[]>([]);
  const [undoStack, setUndoStack] = useState<Stroke[][]>([]);
  const [redoStack, setRedoStack] = useState<Stroke[][]>([]);
  const [tool, setTool] = useState<DrawTool>("pen");
  const [stylusOnly, setStylusOnly] = useState(false);
  const [penWidth, setPenWidth] = useState<number>(7);
  const [multiLine, setMultiLine] = useState<boolean>(
    exerciseType === "sentence"
  );
  const [rowCount, setRowCount] = useState<number>(DEFAULT_MULTI_ROWS);
  const [joinMode, setJoinMode] = useState<JoinMode>("auto");
  const [expanded, setExpanded] = useState(false);
  const [recognizing, setRecognizing] = useState(false);
  const [detectedLines, setDetectedLines] = useState<string[]>([]);
  const [ocrError, setOcrError] = useState<string | null>(null);

  const canvasWidth = 1100;
  const canvasHeight = multiLine ? rowCount * ROW_PIXEL_HEIGHT : 420;

  const occupiedRows = useMemo(() => {
    const set = new Set<number>();
    if (!multiLine || strokes.length === 0) return set;
    const assigned = assignStrokesToRows(strokes, rowCount, canvasHeight);
    for (const r of assigned) set.add(r);
    return set;
  }, [multiLine, strokes, rowCount, canvasHeight]);

  const redraw = useCallback(
    (list: Stroke[], liveStroke: Stroke | null = null) => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;

      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      const allStrokes = liveStroke ? [...list, liveStroke] : list;
      drawStrokesOnContext(ctx, allStrokes);
    },
    []
  );

  useEffect(() => {
    setStrokes([]);
    setUndoStack([]);
    setRedoStack([]);
    setTool("pen");
    activeStrokeRef.current = null;
    activePointerIdRef.current = null;
    eraseSnapshotRef.current = null;
    erasedChangedRef.current = false;
    isDrawingRef.current = false;
    setMultiLine(exerciseType === "sentence");
    setRowCount(DEFAULT_MULTI_ROWS);
    setJoinMode("auto");
    setExpanded(false);
    setDetectedLines([]);
    setOcrError(null);
    rowCacheRef.current.clear();
    redraw([]);
  }, [exerciseType, exerciseId, redraw]);

  useEffect(() => {
    redraw(strokes);
  }, [strokes, canvasHeight, redraw]);

  const commitStrokes = useCallback(
    (nextStrokes: Stroke[], prevSnapshot?: Stroke[]) => {
      const base = prevSnapshot ?? strokes;
      setUndoStack((prev) => [...prev.slice(-29), base]);
      setRedoStack([]);
      setStrokes(nextStrokes);
    },
    [strokes]
  );

  const toCanvasPoint = (e: PointerEvent<HTMLCanvasElement>): Point => {
    const canvas = canvasRef.current!;
    const rect = canvas.getBoundingClientRect();
    const scaleX = rect.width > 0 ? canvas.width / rect.width : 1;
    const scaleY = rect.height > 0 ? canvas.height / rect.height : 1;
    const clientX = Number.isFinite(e.clientX) ? e.clientX : 0;
    const clientY = Number.isFinite(e.clientY) ? e.clientY : 0;
    return {
      x: (clientX - rect.left) * scaleX,
      y: (clientY - rect.top) * scaleY,
    };
  };

  const eraseAtPoint = (pt: Point) => {
    setStrokes((prev) => {
      const filtered = prev.filter(
        (s) => !isPointNearStroke(pt, s, Math.max(16, s.width + 10))
      );
      if (filtered.length === prev.length) return prev;
      erasedChangedRef.current = true;
      return filtered;
    });
  };

  const handlePointerDown = (e: PointerEvent<HTMLCanvasElement>) => {
    if (disabled || recognizing) return;
    if (stylusOnly && e.pointerType === "touch") return;
    if (activePointerIdRef.current !== null && activePointerIdRef.current !== e.pointerId) {
      return;
    }

    e.preventDefault();
    try {
      e.currentTarget.setPointerCapture(e.pointerId);
    } catch {
      // jsdom or unsupported synthetic pointer capture
    }

    activePointerIdRef.current = e.pointerId;
    isDrawingRef.current = true;
    setOcrError(null);

    const pt = toCanvasPoint(e);
    if (tool === "eraser") {
      eraseSnapshotRef.current = strokes;
      erasedChangedRef.current = false;
      eraseAtPoint(pt);
      return;
    }

    activeStrokeRef.current = { width: penWidth, points: [pt] };
    redraw(strokes, activeStrokeRef.current);
  };

  const handlePointerMove = (e: PointerEvent<HTMLCanvasElement>) => {
    if (!isDrawingRef.current) return;
    if (
      activePointerIdRef.current !== null &&
      e.pointerId !== activePointerIdRef.current
    ) {
      return;
    }

    const pt = toCanvasPoint(e);
    if (tool === "eraser") {
      eraseAtPoint(pt);
      return;
    }
    if (!activeStrokeRef.current) return;
    activeStrokeRef.current.points.push(pt);
    redraw(strokes, activeStrokeRef.current);
  };

  const finishStroke = (e?: PointerEvent<HTMLCanvasElement>) => {
    if (
      e &&
      activePointerIdRef.current !== null &&
      e.pointerId !== activePointerIdRef.current
    ) {
      return;
    }
    if (!isDrawingRef.current) return;
    isDrawingRef.current = false;
    activePointerIdRef.current = null;

    if (tool === "eraser") {
      const snap = eraseSnapshotRef.current;
      const changed = erasedChangedRef.current;
      eraseSnapshotRef.current = null;
      erasedChangedRef.current = false;
      if (snap && changed) {
        setUndoStack((prev) => [...prev.slice(-29), snap]);
        setRedoStack([]);
      }
      return;
    }

    if (!activeStrokeRef.current) return;
    const finished = activeStrokeRef.current;
    activeStrokeRef.current = null;
    commitStrokes([...strokes, finished]);
  };

  const handleUndo = () => {
    if (undoStack.length === 0) return;
    setOcrError(null);
    const previous = undoStack[undoStack.length - 1];
    setUndoStack((prev) => prev.slice(0, -1));
    setRedoStack((prev) => [...prev, strokes]);
    setStrokes(previous);
  };

  const handleRedo = () => {
    if (redoStack.length === 0) return;
    setOcrError(null);
    const next = redoStack[redoStack.length - 1];
    setRedoStack((prev) => prev.slice(0, -1));
    setUndoStack((prev) => [...prev.slice(-29), strokes]);
    setStrokes(next);
  };

  const handleClear = () => {
    if (strokes.length === 0) return;
    setOcrError(null);
    setDetectedLines([]);
    activeStrokeRef.current = null;
    activePointerIdRef.current = null;
    isDrawingRef.current = false;
    commitStrokes([]);
  };

  const handleClearRow = (targetRow: number) => {
    if (strokes.length === 0 || disabled || recognizing) return;
    const assigned = assignStrokesToRows(strokes, rowCount, canvasHeight);
    const remaining = strokes.filter((_, idx) => assigned[idx] !== targetRow);
    if (remaining.length !== strokes.length) {
      setOcrError(null);
      commitStrokes(remaining);
    }
  };

  const handleRecognize = async (mode: "replace" | "append") => {
    const canvas = canvasRef.current;
    if (!canvas || strokes.length === 0) return;
    setRecognizing(true);
    setOcrError(null);
    setDetectedLines([]);

    try {
      const rowEntries = multiLine
        ? renderRowEntries(strokes, rowCount, canvasWidth, canvasHeight)
        : [];

      if (rowEntries.length > 0) {
        const uncached = rowEntries.filter(
          (entry) => !rowCacheRef.current.has(entry.sig)
        );
        if (uncached.length > 0) {
          const res = await apiClient.recognizeHandwriting({
            line_images_base64: uncached.map((u) => u.dataUrl),
            multi_line: true,
            join_mode: joinMode,
          });
          const returnedLines =
            res.lines && res.lines.length > 0 ? res.lines : [res.text];
          uncached.forEach((entry, idx) => {
            const val = returnedLines[idx] ?? "";
            if (val.trim()) {
              rowCacheRef.current.set(entry.sig, val.trim());
            }
          });
        }

        const orderedLines = rowEntries
          .map((entry) => rowCacheRef.current.get(entry.sig) ?? "")
          .filter((ln) => ln.trim().length > 0);
        const joinedText = joinKhmerLinesLocal(orderedLines, joinMode);

        if (!joinedText.trim()) {
          setOcrError(
            lang === "km"
              ? "មិនអាចស្គាល់អក្សរបានទេ — សូមសាកល្បងសរសេរឲ្យធំ និងច្បាស់បន្តិច។"
              : "Could not read any Khmer text — try writing larger strokes."
          );
          return;
        }
        setDetectedLines(orderedLines);
        onRecognized(joinedText, mode, joinMode);
        return;
      }

      const res = await apiClient.recognizeHandwriting({
        image_base64: canvas.toDataURL("image/png"),
        multi_line: multiLine,
        join_mode: joinMode,
      });
      if (!res.text.trim()) {
        setOcrError(
          lang === "km"
            ? "មិនអាចស្គាល់អក្សរបានទេ — សូមសាកល្បងសរសេរឲ្យធំ និងច្បាស់បន្តិច។"
            : "Could not read any Khmer text — try writing larger strokes."
        );
        return;
      }
      setDetectedLines(
        res.lines && res.lines.length > 0 ? res.lines : [res.text]
      );
      onRecognized(res.text, mode, joinMode);
    } catch (err) {
      setOcrError(
        err instanceof Error
          ? err.message
          : lang === "km"
          ? "មិនអាចបំប្លែងអក្សរសរសេរដៃបានទេ។"
          : "Handwriting recognition failed."
      );
    } finally {
      setRecognizing(false);
    }
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (disabled || recognizing) return;
    if (!(e.ctrlKey || e.metaKey)) return;
    const key = e.key.toLowerCase();
    if (key === "z") {
      e.preventDefault();
      if (e.shiftKey) {
        handleRedo();
      } else {
        handleUndo();
      }
    } else if (key === "y") {
      e.preventDefault();
      handleRedo();
    } else if (e.key === "Enter" && strokes.length > 0) {
      e.preventDefault();
      void handleRecognize("replace");
    }
  };

  return (
    <div
      tabIndex={0}
      onKeyDown={handleKeyDown}
      className={
        expanded
          ? "fixed inset-3 z-50 flex flex-col justify-between gap-3 rounded-3xl border border-stone-300 bg-[#FAF8F5] p-4 shadow-2xl outline-none sm:inset-6 sm:p-6"
          : "space-y-3 outline-none"
      }
    >
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <div
            className="inline-flex rounded-lg border border-stone-200 bg-white p-0.5 text-xs font-medium"
            role="group"
            aria-label={lang === "km" ? "ឧបករណ៍សរសេរ" : "Drawing tool"}
          >
            <button
              type="button"
              onClick={() => setTool("pen")}
              aria-pressed={tool === "pen"}
              className={`rounded-md px-2.5 py-0.5 transition ${
                lang === "km" ? "font-khmer" : ""
              } ${
                tool === "pen"
                  ? "bg-teal-800 text-white"
                  : "text-stone-600 hover:text-stone-900"
              }`}
            >
              {lang === "km" ? "ប៊ិច" : "Pen"}
            </button>
            <button
              type="button"
              onClick={() => setTool("eraser")}
              aria-pressed={tool === "eraser"}
              className={`rounded-md px-2.5 py-0.5 transition ${
                lang === "km" ? "font-khmer" : ""
              } ${
                tool === "eraser"
                  ? "bg-teal-800 text-white"
                  : "text-stone-600 hover:text-stone-900"
              }`}
            >
              {lang === "km" ? "ជ័រលុប" : "Eraser"}
            </button>
          </div>

          {PEN_WIDTHS.map((w) => (
            <button
              key={w}
              type="button"
              onClick={() => {
                setTool("pen");
                setPenWidth(w);
              }}
              aria-label={`Pen size ${w}`}
              aria-pressed={tool === "pen" && penWidth === w}
              className={`flex h-7 w-7 items-center justify-center rounded-lg border transition ${
                tool === "pen" && penWidth === w
                  ? "border-teal-800 bg-teal-50 text-teal-900"
                  : "border-stone-200 bg-white text-stone-600 hover:bg-stone-50"
              }`}
            >
              <span
                className="rounded-full bg-current"
                style={{ width: w + 1, height: w + 1 }}
              />
            </button>
          ))}

          <button
            type="button"
            onClick={() => setStylusOnly((prev) => !prev)}
            aria-pressed={stylusOnly}
            title={
              lang === "km"
                ? "ទទួលយកតែប៊ិច Stylus ដើម្បីការពារការប៉ះដៃដោយចៃដន្យ"
                : "Ignore finger touches so your palm can rest on the screen"
            }
            className={`rounded-lg border px-2.5 py-1 text-xs font-medium transition ${
              lang === "km" ? "font-khmer" : ""
            } ${
              stylusOnly
                ? "border-teal-800 bg-teal-50 text-teal-900"
                : "border-stone-200 bg-white text-stone-600 hover:bg-stone-50"
            }`}
          >
            {lang === "km" ? "Stylus តែប៉ុណ្ណោះ" : "Stylus Only"}
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <div
            className="inline-flex rounded-lg border border-stone-200 bg-white p-0.5 text-xs font-medium"
            role="group"
            aria-label={lang === "km" ? "ចំនួនបន្ទាត់" : "Line mode"}
          >
            <button
              type="button"
              onClick={() => {
                setMultiLine(false);
                setDetectedLines([]);
                rowCacheRef.current.clear();
              }}
              aria-pressed={!multiLine}
              className={`rounded-md px-2.5 py-0.5 transition ${
                lang === "km" ? "font-khmer" : ""
              } ${
                !multiLine
                  ? "bg-teal-800 text-white"
                  : "text-stone-600 hover:text-stone-900"
              }`}
            >
              {lang === "km" ? "១ បន្ទាត់" : "1 Line"}
            </button>
            <button
              type="button"
              onClick={() => {
                setMultiLine(true);
                setDetectedLines([]);
                rowCacheRef.current.clear();
              }}
              aria-pressed={multiLine}
              className={`rounded-md px-2.5 py-0.5 transition ${
                lang === "km" ? "font-khmer" : ""
              } ${
                multiLine
                  ? "bg-teal-800 text-white"
                  : "text-stone-600 hover:text-stone-900"
              }`}
            >
              {lang === "km" ? "ច្រើនបន្ទាត់" : "Multi-Line"}
            </button>
          </div>

          {multiLine && (
            <>
              <button
                type="button"
                onClick={() =>
                  setRowCount((prev) => Math.min(MAX_MULTI_ROWS, prev + 1))
                }
                disabled={rowCount >= MAX_MULTI_ROWS || disabled || recognizing}
                className={`rounded-lg border border-stone-200 bg-white px-2.5 py-1 text-xs font-medium text-stone-700 transition hover:bg-stone-50 disabled:opacity-40 ${
                  lang === "km" ? "font-khmer" : ""
                }`}
              >
                {lang === "km" ? "+ បន្ថែមជួរ" : "+ Row"}
              </button>

              <div
                className="inline-flex rounded-lg border border-stone-200 bg-white p-0.5 text-xs font-medium"
                role="group"
                aria-label={lang === "km" ? "របៀបភ្ជាប់ជួរ" : "Line join mode"}
              >
                <button
                  type="button"
                  onClick={() => setJoinMode("auto")}
                  aria-pressed={joinMode === "auto"}
                  className={`rounded-md px-2 py-0.5 transition ${
                    lang === "km" ? "font-khmer" : ""
                  } ${
                    joinMode === "auto"
                      ? "bg-teal-800 text-white"
                      : "text-stone-600 hover:text-stone-900"
                  }`}
                >
                  {lang === "km" ? "ភ្ជាប់ស្វ័យប្រវត្តិ" : "Auto Join"}
                </button>
                <button
                  type="button"
                  onClick={() => setJoinMode("space")}
                  aria-pressed={joinMode === "space"}
                  className={`rounded-md px-2 py-0.5 transition ${
                    lang === "km" ? "font-khmer" : ""
                  } ${
                    joinMode === "space"
                      ? "bg-teal-800 text-white"
                      : "text-stone-600 hover:text-stone-900"
                  }`}
                >
                  {lang === "km" ? "ដកឃ្លា/ជួរ" : "Space/Line"}
                </button>
              </div>
            </>
          )}

          <button
            type="button"
            onClick={handleUndo}
            disabled={undoStack.length === 0 || disabled || recognizing}
            className={`rounded-lg border border-stone-200 bg-white px-3 py-1 text-xs font-medium text-stone-700 transition hover:bg-stone-50 disabled:opacity-40 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {lang === "km" ? "ថយក្រោយ" : "Undo"}
          </button>
          <button
            type="button"
            onClick={handleRedo}
            disabled={redoStack.length === 0 || disabled || recognizing}
            className={`rounded-lg border border-stone-200 bg-white px-3 py-1 text-xs font-medium text-stone-700 transition hover:bg-stone-50 disabled:opacity-40 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {lang === "km" ? "ទៅមុខ" : "Redo"}
          </button>
          <button
            type="button"
            onClick={handleClear}
            disabled={strokes.length === 0 || disabled || recognizing}
            className={`rounded-lg border border-stone-200 bg-white px-3 py-1 text-xs font-medium text-stone-700 transition hover:bg-stone-50 disabled:opacity-40 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {lang === "km" ? "សម្អាត" : "Clear"}
          </button>
          <button
            type="button"
            onClick={() => setExpanded((prev) => !prev)}
            className={`rounded-lg border border-stone-200 bg-white px-3 py-1 text-xs font-medium text-stone-700 transition hover:bg-stone-50 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {expanded
              ? lang === "km"
                ? "បង្រួម"
                : "Minimize"
              : lang === "km"
              ? "ពង្រីក"
              : "Expand"}
          </button>
        </div>
      </div>

      {/* Drawing Pad with Ruled Row Lanes & Non-Exported Guide Lines */}
      <div
        className={`relative overflow-hidden rounded-2xl border border-stone-300 bg-white shadow-inner ${
          expanded ? "flex flex-1 items-center justify-center" : ""
        }`}
      >
        <div className="pointer-events-none absolute inset-0 flex flex-col">
          {!multiLine ? (
            <div aria-hidden="true" className="relative flex-1">
              <div className="absolute inset-x-4 top-[58%] border-b border-dashed border-stone-200" />
            </div>
          ) : (
            Array.from({ length: rowCount }, (_, idx) => (
              <div
                key={idx}
                className={`relative flex-1 ${
                  idx > 0 ? "border-t border-stone-200/80" : ""
                }`}
              >
                <span
                  aria-hidden="true"
                  className="absolute left-2.5 top-2 select-none font-mono text-[10px] font-semibold text-stone-300"
                >
                  {idx + 1}
                </span>
                <div
                  aria-hidden="true"
                  className="absolute inset-x-4 top-[58%] border-b border-dashed border-stone-200/80"
                />
                {occupiedRows.has(idx) && (
                  <button
                    type="button"
                    onClick={() => handleClearRow(idx)}
                    aria-label={`Clear row ${idx + 1}`}
                    title={`Clear row ${idx + 1}`}
                    className="pointer-events-auto absolute right-2 top-1.5 rounded-md border border-stone-200 bg-white/90 px-1.5 py-0.5 text-[10px] font-semibold text-stone-500 shadow-sm transition hover:border-rose-300 hover:text-rose-600"
                  >
                    ×
                  </button>
                )}
              </div>
            ))
          )}
        </div>

        <canvas
          ref={canvasRef}
          width={canvasWidth}
          height={canvasHeight}
          aria-label={
            lang === "km" ? "ផ្ទាំងសរសេរអក្សរខ្មែរដោយដៃ" : "Khmer handwriting canvas"
          }
          onPointerDown={handlePointerDown}
          onPointerMove={handlePointerMove}
          onPointerUp={finishStroke}
          onPointerCancel={finishStroke}
          className={`block w-full touch-none bg-transparent ${
            tool === "eraser" ? "cursor-cell" : "cursor-crosshair"
          } ${expanded ? "max-h-full w-auto max-w-full" : ""}`}
          style={{ aspectRatio: `${canvasWidth} / ${canvasHeight}` }}
        />

        {strokes.length === 0 && (
          <p
            className={`pointer-events-none absolute inset-0 flex items-center justify-center text-sm text-stone-400 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {multiLine
              ? lang === "km"
                ? `សរសេរមួយបន្ទាត់ក្នុងជួរ 1..${rowCount}`
                : `Write 1 line per row (1–${rowCount})`
              : lang === "km"
              ? "សរសេរអក្សរខ្មែរនៅទីនេះដោយប្រើដៃ ឬ Mouse"
              : "Draw Khmer script here with mouse, touch, or stylus"}
          </p>
        )}
      </div>

      {/* OCR Trigger Buttons */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => void handleRecognize("replace")}
            disabled={strokes.length === 0 || disabled || recognizing}
            className={`rounded-xl bg-amber-600 px-5 py-2.5 text-xs font-semibold text-white shadow-sm transition hover:bg-amber-700 disabled:cursor-not-allowed disabled:opacity-50 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {recognizing
              ? lang === "km"
                ? "កំពុងអានអក្សរ..."
                : "Recognizing..."
              : lang === "km"
              ? "បំប្លែងជាអក្សរខ្មែរ"
              : "Recognize Handwriting"}
          </button>

          {hasExistingAnswer && (
            <button
              type="button"
              onClick={() => void handleRecognize("append")}
              disabled={strokes.length === 0 || disabled || recognizing}
              className={`rounded-xl border border-amber-300 bg-amber-50 px-3.5 py-2.5 text-xs font-semibold text-amber-900 transition hover:bg-amber-100 disabled:opacity-50 ${
                lang === "km" ? "font-khmer" : ""
              }`}
            >
              {lang === "km" ? "+ បន្ថែមចូលចម្លើយ" : "+ Append to Answer"}
            </button>
          )}
        </div>

        {expanded && (
          <button
            type="button"
            onClick={() => setExpanded(false)}
            className={`rounded-xl border border-stone-300 bg-white px-4 py-2 text-xs font-semibold text-stone-700 hover:bg-stone-50 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {lang === "km" ? "រួចរាល់" : "Done"}
          </button>
        )}
      </div>

      {detectedLines.length > 0 && (
        <div className="flex flex-wrap items-center gap-2 text-xs text-stone-600">
          <span
            className={`rounded-full bg-teal-50 px-2.5 py-0.5 font-semibold text-teal-800 ${
              lang === "km" ? "font-khmer" : ""
            }`}
          >
            {lang === "km"
              ? `រកឃើញ ${detectedLines.length} បន្ទាត់`
              : `Detected ${detectedLines.length} ${
                  detectedLines.length === 1 ? "line" : "lines"
                }`}
          </span>
          {detectedLines.length > 1 &&
            detectedLines.map((ln, idx) => (
              <span
                key={idx}
                className="rounded-lg border border-stone-200 bg-white px-2 py-0.5 font-khmer text-stone-700"
              >
                {idx + 1}: {ln}
              </span>
            ))}
        </div>
      )}

      {ocrError && (
        <p className="text-xs font-medium text-rose-600" role="alert">
          {ocrError}
        </p>
      )}
    </div>
  );
}
