"use client";

import { useEffect, useRef, useState } from "react";
import { Send, X, Sparkles, Database, Trash2 } from "lucide-react";
import { apiFetch, soundFX } from "@/lib/api";

interface ChatMessage {
  role: "user" | "assistant";
  text: string;
  sql?: string | null;
  model?: string;
}

const QUICK_CHIPS = [
  "Show me all active projects and their client SLAs.",
  "Who has the highest employee workload right now?",
  "Show unresolved critical bugs and GitHub staging issues.",
  "Verify database SHA-256 audit log integrity.",
];

const DIRECTIONS = [
  "up-left",
  "up",
  "up-right",
  "left",
  "center",
  "right",
  "down-left",
  "down",
  "down-right",
] as const;

const REACTIONS = [
  "blink",
  "heart",
  "sparkle",
  "surprised",
  "wink",
  "bashful",
  "sleepy",
  "dizzy",
  "delighted",
] as const;

const CLOCKWISE = [
  "right",
  "down-right",
  "down",
  "down-left",
  "left",
  "up-left",
  "up",
  "up-right",
] as const;

const SECTOR = (Math.PI * 2) / CLOCKWISE.length;
const HYSTERESIS = 0.12;
const DEAD_ZONE = 70;
const PAYOFFS: Array<(typeof REACTIONS)[number]> = ["heart", "sparkle", "delighted"];

const FUNNY_MESSAGES = [
  "G'day mate! Click me to chat with NexusCore AI 🐨",
  "Boop! All 27 relational tables are 3NF/BCNF verified 🛡️",
  "ACID locks active: No concurrency anomalies on my watch! ⚡",
  "11,041 synthetic rows seeded with SHA-256 audit chaining! 🔐",
  "NASA & Snow particle sceneries are synced and shining ✨",
  "💖 Keep shipping clean code, mate!",
  "💫 Whoa mate, too many boops! Getting dizzy here...",
];

const SQUASH_KEYFRAMES = [
  { transform: "scale(1, 1)", easing: "ease-in" },
  { transform: "scale(1.10, 0.86)", offset: 0.18, easing: "ease-out" },
  { transform: "scale(0.95, 1.08)", offset: 0.45, easing: "ease-in-out" },
  { transform: "scale(1.03, 0.97)", offset: 0.72, easing: "ease-in-out" },
  { transform: "scale(1, 1)" },
];

function getCellPosition(index: number): string {
  const col = (index % 3) * 50;
  const row = Math.floor(index / 3) * 50;
  return `${col}% ${row}%`;
}

function wrapAngle(angle: number): number {
  return Math.atan2(Math.sin(angle), Math.cos(angle));
}

export function GeminiAssistantWidget() {
  const [open, setOpen] = useState(false);
  const [prompt, setPrompt] = useState("");
  const [loading, setLoading] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      role: "assistant",
      text: "G'day! I am NexusCore AI (Gemini 2.5 Flash). Ask me about active projects, developer workloads, critical bugs, or audit logs.",
      model: "gemini-2.5-flash",
    },
  ]);

  // Mascot state
  const [direction, setDirection] = useState<(typeof DIRECTIONS)[number]>("center");
  const [reaction, setReaction] = useState<(typeof REACTIONS)[number] | null>(null);
  const [speech, setSpeech] = useState<string>(FUNNY_MESSAGES[0]);
  const [speechVisible, setSpeechVisible] = useState(false);

  const btnRef = useRef<HTMLButtonElement>(null);
  const squashRef = useRef<HTMLSpanElement>(null);
  const sectorRef = useRef<number>(-1);
  const boopsRef = useRef<{ count: number; at: number }>({ count: 0, at: 0 });
  const msgIdxRef = useRef<number>(0);
  const timersRef = useRef<Array<ReturnType<typeof setTimeout>>>([]);
  const bubbleTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    const updateAim = (clientX: number, clientY: number) => {
      const btn = btnRef.current;
      if (!btn) return;
      const box = btn.getBoundingClientRect();
      const dx = clientX - (box.left + box.width / 2);
      const dy = clientY - (box.top + box.height / 2);

      if (Math.hypot(dx, dy) < DEAD_ZONE) {
        sectorRef.current = -1;
        setDirection("center");
        return;
      }

      const angle = Math.atan2(dy, dx);
      if (
        sectorRef.current !== -1 &&
        Math.abs(wrapAngle(angle - sectorRef.current * SECTOR)) < SECTOR / 2 + HYSTERESIS
      ) {
        return;
      }

      const nextSector = (Math.round(angle / SECTOR) + CLOCKWISE.length) % CLOCKWISE.length;
      sectorRef.current = nextSector;
      setDirection(CLOCKWISE[nextSector]);
    };

    const onPointerMove = (e: PointerEvent) => updateAim(e.clientX, e.clientY);
    window.addEventListener("pointermove", onPointerMove, { passive: true });
    return () => {
      window.removeEventListener("pointermove", onPointerMove);
      timersRef.current.forEach(clearTimeout);
      if (bubbleTimerRef.current) clearTimeout(bubbleTimerRef.current);
    };
  }, []);

  function showSpeech(text: string, duration = 2600) {
    setSpeech(text);
    setSpeechVisible(true);
    if (bubbleTimerRef.current) clearTimeout(bubbleTimerRef.current);
    bubbleTimerRef.current = setTimeout(() => setSpeechVisible(false), duration);
  }

  function handleBoopAndToggle() {
    timersRef.current.forEach(clearTimeout);
    timersRef.current = [];

    const now = Date.now();
    boopsRef.current.count = now - boopsRef.current.at < 1600 ? boopsRef.current.count + 1 : 1;
    boopsRef.current.at = now;

    if (boopsRef.current.count >= 4) {
      boopsRef.current.count = 0;
      setReaction("dizzy");
      soundFX.playTone(320, 0.14, "sine", 0.08);
      showSpeech(FUNNY_MESSAGES[6], 1400);
      timersRef.current.push(setTimeout(() => setReaction(null), 1100));
    } else {
      setReaction("blink");
      soundFX.playTone(580 + boopsRef.current.count * 80, 0.1, "sine", 0.06);
      const payoff = PAYOFFS[(boopsRef.current.count - 1) % PAYOFFS.length];
      timersRef.current.push(setTimeout(() => setReaction(payoff), 120));
      timersRef.current.push(setTimeout(() => setReaction(null), 560));

      msgIdxRef.current = (msgIdxRef.current + 1) % (FUNNY_MESSAGES.length - 1);
      showSpeech(
        !open ? "NexusCore AI opened! Ask me anything 🐨" : FUNNY_MESSAGES[msgIdxRef.current],
        2500
      );
    }

    if (
      squashRef.current &&
      typeof squashRef.current.animate === "function" &&
      !window.matchMedia("(prefers-reduced-motion: reduce)").matches
    ) {
      squashRef.current.animate(SQUASH_KEYFRAMES, { duration: 420, easing: "linear" });
    }

    setOpen((v) => !v);
  }

  async function sendPrompt(textToSend?: string) {
    const q = (textToSend ?? prompt).trim();
    if (!q || loading) return;

    soundFX.playClick();
    setMessages((prev) => [...prev, { role: "user", text: q }]);
    if (!textToSend) setPrompt("");
    setLoading(true);

    try {
      const res = await apiFetch<{
        response_summary: string;
        generated_sql?: string | null;
        model_version: string;
      }>("/api/gemini/query", {
        method: "POST",
        body: JSON.stringify({ prompt: q }),
      });
      soundFX.playSuccess();
      setReaction("heart");
      setTimeout(() => setReaction(null), 1200);
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: res.response_summary,
          sql: res.generated_sql,
          model: res.model_version,
        },
      ]);
    } catch (err) {
      soundFX.playWarning();
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          text: `Error querying Gemini AI: ${err instanceof Error ? err.message : "Unknown error"}`,
        },
      ]);
    } finally {
      setLoading(false);
    }
  }

  const dirPos = getCellPosition(Math.max(0, DIRECTIONS.indexOf(direction)));
  const rxPos = getCellPosition(Math.max(0, reaction ? REACTIONS.indexOf(reaction) : 0));

  return (
    <>
      {/* Interactive Koala Mascot (Bottom Right) */}
      <div className="fixed bottom-4 right-5 z-40 w-[132px] h-[132px] select-none group">
        {/* Speech Bubble */}
        <div
          className={`pointer-events-none absolute bottom-[126px] right-0 w-56 px-3 py-2 rounded-xl bg-slate-900/95 border border-sky-400/40 text-[11px] text-slate-100 shadow-xl transition-all duration-200 ${
            speechVisible
              ? "opacity-100 translate-y-0"
              : "opacity-0 translate-y-2 group-hover:opacity-100 group-hover:translate-y-0"
          }`}
        >
          {speech}
        </div>

        <button
          ref={btnRef}
          type="button"
          onClick={handleBoopAndToggle}
          aria-label="Boop the Koala Mascot to access NexusCore AI"
          className="relative block w-full h-full p-0 border-0 bg-transparent cursor-pointer transition-transform duration-200 hover:-translate-y-1 hover:scale-105 focus:outline-none"
        >
          <span ref={squashRef} className="relative block w-full h-full origin-[50%_78%]">
            <span
              className="absolute inset-0 bg-[length:300%_300%] bg-no-repeat transition-opacity duration-100 pointer-events-none"
              style={{
                backgroundImage: "url('/mascots/koala-directions.webp')",
                backgroundPosition: dirPos,
                opacity: reaction ? 0 : 1,
              }}
            />
            <span
              className="absolute inset-0 bg-[length:300%_300%] bg-no-repeat transition-opacity duration-100 pointer-events-none"
              style={{
                backgroundImage: "url('/mascots/koala-reactions.webp')",
                backgroundPosition: rxPos,
                opacity: reaction ? 1 : 0,
              }}
            />
          </span>
        </button>
      </div>

      {/* Gemini AI Chat Dialog Directly Above Mascot */}
      {open && (
        <div className="fixed bottom-40 right-6 z-50 w-96 max-w-[calc(100vw-2rem)] h-[490px] glass-panel rounded-2xl flex flex-col overflow-hidden shadow-2xl">
          <div className="flex items-center justify-between px-4 py-3 border-b border-white/10 bg-slate-950/70">
            <div className="flex items-center gap-2">
              <Sparkles className="w-4 h-4 text-sky-400" />
              <span className="text-sm font-bold text-white">NexusCore Koala AI</span>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => setMessages(messages.slice(0, 1))}
                title="Clear chat"
                className="p-1 rounded-lg text-slate-400 hover:text-white"
              >
                <Trash2 className="w-3.5 h-3.5" />
              </button>
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="p-1 rounded-lg text-slate-400 hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-3 space-y-3">
            {messages.map((m, idx) => (
              <div
                key={idx}
                className={`p-3 rounded-xl text-xs whitespace-pre-wrap ${
                  m.role === "user"
                    ? "bg-sky-500/20 border border-sky-400/30 text-white ml-8"
                    : "bg-slate-900/70 border border-white/10 text-slate-200 mr-4"
                }`}
              >
                <div>{m.text}</div>
                {m.sql && (
                  <div className="mt-2 p-2 rounded-lg bg-slate-950 border border-sky-500/25 font-mono text-[11px] text-sky-300 overflow-x-auto">
                    <div className="flex items-center gap-1 text-[10px] text-slate-400 mb-1">
                      <Database className="w-3 h-3" /> Generated SQL
                    </div>
                    {m.sql}
                  </div>
                )}
                {m.model && <div className="mt-1.5 text-[10px] text-slate-500">{m.model}</div>}
              </div>
            ))}
            {loading && (
              <div className="text-xs text-sky-400 animate-pulse px-2">
                Koala AI analyzing database context...
              </div>
            )}
          </div>

          <div className="px-3 py-2 border-t border-white/10 flex gap-1.5 overflow-x-auto">
            {QUICK_CHIPS.map((c) => (
              <button
                key={c}
                type="button"
                onClick={() => sendPrompt(c)}
                className="px-2.5 py-1 rounded-full bg-white/5 hover:bg-sky-500/15 border border-white/10 text-[10px] text-slate-300 whitespace-nowrap"
              >
                {c.slice(0, 28)}...
              </button>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              sendPrompt();
            }}
            className="p-3 border-t border-white/10 bg-slate-950/60 flex items-center gap-2"
          >
            <input
              type="text"
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder="Ask about projects, workloads, SQL..."
              className="flex-1 bg-slate-900/80 border border-white/10 rounded-xl px-3 py-2 text-xs text-white focus:outline-none focus:border-sky-400"
            />
            <button
              type="submit"
              disabled={loading}
              className="p-2 rounded-xl bg-sky-500 hover:bg-sky-400 text-white disabled:opacity-50"
            >
              <Send className="w-4 h-4" />
            </button>
          </form>
        </div>
      )}
    </>
  );
}
