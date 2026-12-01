import React, { useEffect, useState } from "react";
import { Plus, X } from "lucide-react";
import { crmApi } from "@/services/api";
import { Badge, Card, ErrorBanner, LoadingState } from "@/components/ui";

export function ActivitiesPage() {
  const [rows, setRows] = useState<any[]>([]);
  const [typeFilter, setTypeFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ activity_type: "call", subject: "", outcome: "Positive", description: "" });

  const load = () => {
    setLoading(true);
    crmApi
      .getActivities({ page: 1, page_size: 30, activity_type: typeFilter || undefined })
      .then((res) => setRows(res.items || []))
      .catch((err) => setError(err?.response?.data?.detail || "Failed to load activities."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [typeFilter]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await crmApi.createActivity(form);
      setShowCreate(false);
      setForm({ activity_type: "call", subject: "", outcome: "Positive", description: "" });
      load();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Could not log activity.");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Activities</h1>
          <p className="text-sm text-muted-foreground">Calls, meetings, emails, follow-ups, and customer interaction timelines</p>
        </div>
        <div className="flex gap-2">
          <select value={typeFilter} onChange={(e) => setTypeFilter(e.target.value)} className="rounded-lg border border-border bg-background px-3 py-2 text-sm">
            <option value="">All Activity Types</option>
            {["call", "meeting", "email", "follow_up", "note", "interaction"].map((t) => (
              <option key={t} value={t}>{t.replace("_", " ")}</option>
            ))}
          </select>
          <button onClick={() => setShowCreate(true)} className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground">
            <Plus className="h-4 w-4" /> Log Activity
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} />}
      {loading ? (
        <LoadingState />
      ) : (
        <Card className="divide-y divide-border">
          {rows.map((a) => (
            <div key={a.id} className="flex flex-wrap items-center justify-between gap-2 p-4">
              <div>
                <div className="flex items-center gap-2">
                  <Badge variant="info">{a.activity_type.replace("_", " ")}</Badge>
                  <p className="text-sm font-medium">{a.subject}</p>
                </div>
                {a.description && <p className="mt-1 text-xs text-muted-foreground">{a.description}</p>}
              </div>
              <div className="text-right text-xs text-muted-foreground">
                <p>{a.outcome || "Logged"}</p>
                <p>{new Date(a.occurred_at).toLocaleString()}</p>
              </div>
            </div>
          ))}
        </Card>
      )}

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <Card className="w-full max-w-md p-6">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-base font-semibold">Log Sales Activity</h2>
              <button onClick={() => setShowCreate(false)}><X className="h-4 w-4" /></button>
            </div>
            <form onSubmit={handleCreate} className="space-y-3 text-sm">
              <select value={form.activity_type} onChange={(e) => setForm({ ...form, activity_type: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2">
                {["call", "meeting", "email", "follow_up", "note", "interaction"].map((t) => <option key={t} value={t}>{t}</option>)}
              </select>
              <input required placeholder="Subject" value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2" />
              <input placeholder="Outcome" value={form.outcome} onChange={(e) => setForm({ ...form, outcome: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2" />
              <textarea placeholder="Notes / details" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2" rows={3} />
              <button type="submit" className="w-full rounded-lg bg-primary py-2 font-medium text-primary-foreground">Save Activity</button>
            </form>
          </Card>
        </div>
      )}
    </div>
  );
}
