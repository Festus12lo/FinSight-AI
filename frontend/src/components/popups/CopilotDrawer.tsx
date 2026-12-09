"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, Bot, CheckCircle2, Info, Send, Sparkles, X } from "lucide-react";
import { sendAIChat } from "@/lib/api";
import type { AIChatMessage, AIInsightsResponse } from "@/lib/types";

interface CopilotDrawerProps {
  open: boolean;
  onClose: () => void;
  insightsData: AIInsightsResponse | null;
  isStudentMode: boolean;
}

const DEFAULT_STUDENT_PROMPTS = [
  "How much can I safely spend per day this month?",
  "Where did most of my pocket money go?",
  "Are there any unusual spends or UPI micro-leaks?",
];

const DEFAULT_EARNER_PROMPTS = [
  "Where is most of my money going this month?",
  "Which categories are over budget or unusual?",
  "What is next month's ML expense forecast?",
];

const SEVERITY_STYLE = {
  positive: { icon: CheckCircle2, color: "text-primary", border: "border-l-primary" },
  warning: { icon: AlertTriangle, color: "text-amber-400", border: "border-l-amber-400" },
  info: { icon: Info, color: "text-secondary", border: "border-l-secondary" },
};

export function CopilotDrawer({
  open,
  onClose,
  insightsData,
  isStudentMode,
}: CopilotDrawerProps) {
  const [messages, setMessages] = useState<AIChatMessage[]>([
    {
      role: "assistant",
      content:
        "Hi! Ask me anything about your balances, UPI micro-spends, ML expense forecasts, or monthly budgets.",
    },
  ]);
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [suggestions, setSuggestions] = useState<string[]>(
    isStudentMode ? DEFAULT_STUDENT_PROMPTS : DEFAULT_EARNER_PROMPTS
  );

  useEffect(() => {
    setSuggestions(isStudentMode ? DEFAULT_STUDENT_PROMPTS : DEFAULT_EARNER_PROMPTS);
  }, [isStudentMode]);

  if (!open) return null;

  async function handleAsk(questionText?: string) {
    const query = (questionText ?? input).trim();
    if (!query || sending) return;

    const nextHistory: AIChatMessage[] = [...messages, { role: "user", content: query }];
    setMessages(nextHistory);
    if (!questionText) setInput("");
    setSending(true);

    try {
      const res = await sendAIChat(query, messages);
      if (res.suggested_questions.length > 0) {
        setSuggestions(res.suggested_questions);
      }
      setMessages([...nextHistory, { role: "assistant", content: res.answer }]);
    } catch {
      setMessages([
        ...nextHistory,
        {
          role: "assistant",
          content: "Unable to connect to the FinSight AI service right now.",
        },
      ]);
    } finally {
      setSending(false);
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/60 backdrop-blur-sm">
      <div className="flex h-full w-full max-w-md flex-col border-l border-white/[0.1] bg-surface-container-low shadow-2xl">
        <div className="flex items-center justify-between border-b border-white/[0.07] px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="rounded-lg bg-secondary/15 p-2 text-secondary">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <h3 className="text-sm font-semibold text-on-surface">
                FinSight AI Assistant
              </h3>
              <p className="font-mono text-[10px] uppercase tracking-wider text-secondary">
                {insightsData?.provider_mode === "gemini"
                  ? "Gemini Live"
                  : insightsData?.provider_mode === "openai"
                  ? "OpenAI Live"
                  : "Grounded SQL + ML Mode"}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-lg p-1.5 text-on-surface-variant hover:bg-surface-container-high hover:text-on-surface"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-6 py-5">
          {insightsData && (
            <div className="space-y-2.5">
              <p className="font-mono text-[10px] uppercase tracking-widest text-on-surface-variant">
                Executive Signals
              </p>
              <div className="space-y-2">
                {insightsData.insights.map((item) => {
                  const st = SEVERITY_STYLE[item.severity];
                  const Icon = st.icon;
                  return (
                    <div
                      key={item.id}
                      className={`rounded-lg border border-white/[0.06] border-l-2 ${st.border} bg-surface-container-lowest/80 p-3`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="flex items-center gap-1.5 text-xs font-medium text-on-surface">
                          <Icon className={`h-3.5 w-3.5 ${st.color}`} />
                          {item.title}
                        </span>
                        {item.metric && (
                          <span className="font-mono text-[10px] text-secondary">
                            {item.metric}
                          </span>
                        )}
                      </div>
                      <p className="mt-1 text-xs leading-relaxed text-on-surface-variant">
                        {item.detail}
                      </p>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          <div className="space-y-3">
            <div className="flex items-center gap-1.5 font-mono text-[10px] uppercase tracking-widest text-on-surface-variant">
              <Bot className="h-3.5 w-3.5 text-secondary" />
              Ask About Your Data
            </div>
            <div className="space-y-2.5 text-xs">
              {messages.map((msg, idx) => (
                <div
                  key={idx}
                  className={`rounded-xl px-3.5 py-2.5 leading-relaxed ${
                    msg.role === "user"
                      ? "ml-8 bg-surface-container-high text-on-surface"
                      : "mr-4 border border-white/[0.07] bg-surface-container-lowest text-on-surface"
                  }`}
                >
                  {msg.content}
                </div>
              ))}
              {sending && (
                <div className="mr-4 rounded-xl border border-white/[0.07] bg-surface-container-lowest px-3.5 py-2.5 font-mono text-[11px] text-secondary">
                  Analyzing SQL records &amp; ML forecasts...
                </div>
              )}
            </div>
          </div>
        </div>

        <div className="border-t border-white/[0.07] bg-surface-container-lowest/80 p-4">
          <div className="mb-3 flex flex-wrap gap-1.5">
            {suggestions.slice(0, 3).map((prompt) => (
              <button
                key={prompt}
                type="button"
                onClick={() => void handleAsk(prompt)}
                className="rounded-full border border-white/[0.08] bg-surface-container-low px-2.5 py-1 font-mono text-[10px] text-on-surface-variant transition hover:border-secondary/50 hover:text-secondary"
              >
                {prompt}
              </button>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void handleAsk();
            }}
            className="flex items-center gap-2"
          >
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Ask anything about your money..."
              className="w-full rounded-lg border border-white/[0.1] bg-surface-container-low px-3.5 py-2 text-xs text-on-surface placeholder-outline focus:border-secondary focus:outline-none"
            />
            <button
              type="submit"
              disabled={sending || !input.trim()}
              className="rounded-lg bg-primary-container p-2 text-on-primary transition hover:bg-primary disabled:opacity-40"
            >
              <Send className="h-4 w-4" />
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
