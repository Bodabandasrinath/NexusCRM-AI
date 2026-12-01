import React, { useState } from "react";
import { Bot, Database, Send } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { crmApi } from "@/services/api";
import { Badge, Card, ErrorBanner } from "@/components/ui";

const SUGGESTED_QUESTIONS = [
  "Who are our highest-value customers?",
  "Which customers have not purchased recently?",
  "Show customers with high churn risk.",
  "What are the most common customer complaints?",
  "Which leads have the highest conversion probability?",
  "Which sales representative performs best?",
  "What is our predicted revenue next month?",
  "Compare this month's revenue with last month.",
  "Which customer segments generate the most revenue?",
  "What are our biggest business risks?",
];

export function AiAssistantPage() {
  const [question, setQuestion] = useState("");
  const [messages, setMessages] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [ingestMsg, setIngestMsg] = useState("");
  const [error, setError] = useState("");

  const ask = async (q: string) => {
    const trimmed = q.trim();
    if (!trimmed) return;
    setLoading(true);
    setError("");
    try {
      const res = await crmApi.aiChat(trimmed);
      setMessages((prev) => [...prev, res]);
      setQuestion("");
    } catch (err: any) {
      setError(err?.response?.data?.detail || "AI Assistant query failed.");
    } finally {
      setLoading(false);
    }
  };

  const handleIngest = async () => {
    setIngestMsg("");
    setError("");
    try {
      const res = await crmApi.aiIngest();
      setIngestMsg(`Indexed ${res.chunks_indexed} chunks across ${res.source_documents} CRM documents into ChromaDB.`);
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Knowledge ingestion failed.");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">RAG AI Business Assistant</h1>
          <p className="text-sm text-muted-foreground">
            Grounded natural-language analytics combining permission-scoped SQL queries and ChromaDB vector retrieval
          </p>
        </div>
        <button onClick={handleIngest} className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3 py-2 text-xs font-medium hover:bg-muted">
          <Database className="h-3.5 w-3.5 text-primary" /> Sync ChromaDB Knowledge
        </button>
      </div>

      {error && <ErrorBanner message={error} />}
      {ingestMsg && <div className="rounded-lg border border-emerald-300 bg-emerald-50 px-4 py-2 text-xs text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300">{ingestMsg}</div>}

      {/* Quick Prompt Chips */}
      <Card className="p-4">
        <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">Sample Executive Questions</p>
        <div className="flex flex-wrap gap-2">
          {SUGGESTED_QUESTIONS.map((q) => (
            <button
              key={q}
              onClick={() => ask(q)}
              disabled={loading}
              className="rounded-lg border border-border px-3 py-1.5 text-xs hover:bg-muted"
            >
              {q}
            </button>
          ))}
        </div>
      </Card>

      {/* Ask Form */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          ask(question);
        }}
        className="flex gap-2"
      >
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="Ask about customers, churn risk, lead conversion, revenue trends, or complaints..."
          className="flex-1 rounded-xl border border-border bg-card px-4 py-3 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
        />
        <button
          type="submit"
          disabled={loading || !question.trim()}
          className="inline-flex items-center gap-2 rounded-xl bg-primary px-5 py-3 text-sm font-medium text-primary-foreground disabled:opacity-50"
        >
          <Send className="h-4 w-4" />
          {loading ? "Analyzing..." : "Ask"}
        </button>
      </form>

      {/* Structured Responses */}
      <div className="space-y-5">
        {messages.map((m, idx) => (
          <Card key={idx} className="p-5 space-y-4">
            <div className="flex items-start justify-between gap-2 border-b border-border pb-3">
              <div>
                <p className="text-xs font-medium text-muted-foreground">Question</p>
                <p className="text-sm font-semibold">{m.question}</p>
              </div>
              <Badge variant="info">{m.engine}</Badge>
            </div>

            <div className="flex items-start gap-3">
              <div className="rounded-lg bg-primary/10 p-2 text-primary">
                <Bot className="h-5 w-5" />
              </div>
              <div className="space-y-2 text-sm">
                <p className="leading-relaxed">{m.answer}</p>
                <p className="text-xs text-muted-foreground">Method: {m.explanation}</p>
              </div>
            </div>

            {m.metrics && Object.keys(m.metrics).length > 0 && (
              <div className="flex flex-wrap gap-3">
                {Object.entries(m.metrics).map(([k, v]) => (
                  <div key={k} className="rounded-lg border border-border px-3 py-2 text-xs">
                    <span className="text-muted-foreground">{k.replace(/_/g, " ")}: </span>
                    <span className="font-semibold">{String(v)}</span>
                  </div>
                ))}
              </div>
            )}

            {m.chart && m.chart.data?.length > 0 && (
              <div className="h-56 rounded-lg border border-border p-3">
                <p className="mb-2 text-xs font-semibold">{m.chart.title}</p>
                <ResponsiveContainer width="100%" height="88%">
                  {m.chart.type === "line" ? (
                    <LineChart data={m.chart.data}>
                      <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                      <XAxis dataKey={m.chart.xKey} tick={{ fontSize: 10 }} />
                      <YAxis tick={{ fontSize: 10 }} />
                      <Tooltip />
                      <Line type="monotone" dataKey={m.chart.yKey} stroke="#2563eb" strokeWidth={2} />
                    </LineChart>
                  ) : (
                    <BarChart data={m.chart.data}>
                      <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                      <XAxis dataKey={m.chart.xKey} tick={{ fontSize: 10 }} />
                      <YAxis tick={{ fontSize: 10 }} />
                      <Tooltip />
                      <Bar dataKey={m.chart.yKey} fill="#2563eb" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  )}
                </ResponsiveContainer>
              </div>
            )}

            {m.records?.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border text-muted-foreground uppercase">
                    <tr>
                      {Object.keys(m.records[0]).map((col) => (
                        <th key={col} className="py-1.5 pr-3">{col.replace(/_/g, " ")}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {m.records.slice(0, 8).map((row: any, rIdx: number) => (
                      <tr key={rIdx}>
                        {Object.values(row).map((val: any, cIdx: number) => (
                          <td key={cIdx} className="py-1.5 pr-3">{typeof val === "object" ? JSON.stringify(val) : String(val ?? "—")}</td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {m.recommended_actions?.length > 0 && (
              <div className="rounded-lg bg-muted/50 p-3 text-xs">
                <p className="font-semibold">Recommended Actions</p>
                <ul className="mt-1 list-disc pl-4 space-y-1 text-muted-foreground">
                  {m.recommended_actions.map((act: string, i: number) => <li key={i}>{act}</li>)}
                </ul>
              </div>
            )}
          </Card>
        ))}
      </div>
    </div>
  );
}
