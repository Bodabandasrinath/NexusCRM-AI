import React, { useEffect, useState } from "react";
import { CheckCircle2, Plus, X } from "lucide-react";
import { crmApi } from "@/services/api";
import { Badge, Card, ErrorBanner, LoadingState } from "@/components/ui";

export function TasksPage() {
  const [rows, setRows] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ title: "", priority: "medium", description: "" });

  const load = () => {
    setLoading(true);
    crmApi
      .getTasks({ page: 1, page_size: 40 })
      .then((res) => setRows(res.items || []))
      .catch((err) => setError(err?.response?.data?.detail || "Failed to load tasks."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const markComplete = async (id: number) => {
    await crmApi.updateTask(id, { status: "completed" });
    load();
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    await crmApi.createTask(form);
    setShowCreate(false);
    setForm({ title: "", priority: "medium", description: "" });
    load();
  };

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Tasks & Reminders</h1>
          <p className="text-sm text-muted-foreground">Follow-up tasks across leads, deals, and renewals</p>
        </div>
        <button onClick={() => setShowCreate(true)} className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground">
          <Plus className="h-4 w-4" /> New Task
        </button>
      </div>

      {error && <ErrorBanner message={error} />}
      {loading ? (
        <LoadingState />
      ) : (
        <Card className="divide-y divide-border">
          {rows.map((t) => (
            <div key={t.id} className="flex items-center justify-between p-4 text-sm">
              <div>
                <p className={`font-medium ${t.status === "completed" ? "line-through text-muted-foreground" : ""}`}>{t.title}</p>
                {t.description && <p className="text-xs text-muted-foreground">{t.description}</p>}
              </div>
              <div className="flex items-center gap-2">
                <Badge variant={t.priority === "high" ? "danger" : "neutral"}>{t.priority}</Badge>
                <Badge variant={t.status === "completed" ? "success" : "warning"}>{t.status}</Badge>
                {t.status !== "completed" && (
                  <button onClick={() => markComplete(t.id)} className="inline-flex items-center gap-1 rounded border border-border px-2.5 py-1 text-xs hover:bg-muted">
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" /> Done
                  </button>
                )}
              </div>
            </div>
          ))}
        </Card>
      )}

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <Card className="w-full max-w-md p-6">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-base font-semibold">Create Follow-Up Task</h2>
              <button onClick={() => setShowCreate(false)}><X className="h-4 w-4" /></button>
            </div>
            <form onSubmit={handleCreate} className="space-y-3 text-sm">
              <input required placeholder="Task Title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2" />
              <select value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2">
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
              </select>
              <textarea placeholder="Description" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2" rows={3} />
              <button type="submit" className="w-full rounded-lg bg-primary py-2 font-medium text-primary-foreground">Save Task</button>
            </form>
          </Card>
        </div>
      )}
    </div>
  );
}
