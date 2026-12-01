import React, { useEffect, useState } from "react";
import { Check, Plus, X } from "lucide-react";
import { crmApi } from "@/services/api";
import { Badge, Card, ErrorBanner, LoadingState } from "@/components/ui";

export function TicketsPage() {
  const [rows, setRows] = useState<any[]>([]);
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ subject: "", category: "Integration", priority: "medium", customer_id: "1", description: "" });

  const load = () => {
    setLoading(true);
    crmApi
      .getTickets({ page: 1, page_size: 25, status: statusFilter || undefined })
      .then((res) => setRows(res.items || []))
      .catch((err) => setError(err?.response?.data?.detail || "Failed to load tickets."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [statusFilter]);

  const handleResolve = async (id: number) => {
    await crmApi.updateTicket(id, { status: "Resolved", csat_score: 5 });
    load();
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await crmApi.createTicket({ ...form, customer_id: Number(form.customer_id) || 1 });
      setShowCreate(false);
      load();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Could not create support ticket.");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Support Tickets</h1>
          <p className="text-sm text-muted-foreground">SLA resolution tracking, priority queues, and CSAT feedback</p>
        </div>
        <div className="flex gap-2">
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} className="rounded-lg border border-border bg-background px-3 py-2 text-sm">
            <option value="">All Statuses</option>
            {["Open", "In Progress", "Resolved", "Closed"].map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <button onClick={() => setShowCreate(true)} className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground">
            <Plus className="h-4 w-4" /> New Ticket
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} />}
      {loading ? (
        <LoadingState />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-border bg-muted/40 text-xs uppercase text-muted-foreground">
                <tr>
                  <th className="px-4 py-3">Ticket</th>
                  <th className="px-4 py-3">Category</th>
                  <th className="px-4 py-3">Priority</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Resolution / CSAT</th>
                  <th className="px-4 py-3 text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {rows.map((t) => (
                  <tr key={t.id} className="hover:bg-muted/30">
                    <td className="px-4 py-3">
                      <p className="font-medium">{t.subject}</p>
                      <p className="text-xs text-muted-foreground">{t.ticket_code} • Customer #{t.customer_id}</p>
                    </td>
                    <td className="px-4 py-3 text-xs">{t.category}</td>
                    <td className="px-4 py-3">
                      <Badge variant={t.priority === "urgent" || t.priority === "high" ? "danger" : "neutral"}>{t.priority}</Badge>
                    </td>
                    <td className="px-4 py-3">
                      <Badge variant={t.status === "Open" ? "warning" : t.status === "Resolved" || t.status === "Closed" ? "success" : "info"}>
                        {t.status}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      {t.resolution_hours != null ? `${t.resolution_hours}h` : "Pending"} {t.csat_score ? `• ★ ${t.csat_score}/5` : ""}
                    </td>
                    <td className="px-4 py-3 text-right">
                      {t.status !== "Resolved" && t.status !== "Closed" && (
                        <button onClick={() => handleResolve(t.id)} className="inline-flex items-center gap-1 rounded border border-border px-2.5 py-1 text-xs hover:bg-muted">
                          <Check className="h-3.5 w-3.5 text-emerald-600" /> Resolve
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <Card className="w-full max-w-md p-6">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-base font-semibold">Create Support Ticket</h2>
              <button onClick={() => setShowCreate(false)}><X className="h-4 w-4" /></button>
            </div>
            <form onSubmit={handleCreate} className="space-y-3 text-sm">
              <input required placeholder="Subject" value={form.subject} onChange={(e) => setForm({ ...form, subject: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2" />
              <div className="grid grid-cols-2 gap-2">
                <input required placeholder="Customer ID" type="number" value={form.customer_id} onChange={(e) => setForm({ ...form, customer_id: e.target.value })} className="rounded-lg border border-border bg-background px-3 py-2" />
                <select value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })} className="rounded-lg border border-border bg-background px-3 py-2">
                  <option value="low">low</option>
                  <option value="medium">medium</option>
                  <option value="high">high</option>
                  <option value="urgent">urgent</option>
                </select>
              </div>
              <input placeholder="Category" value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2" />
              <textarea placeholder="Description" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2" rows={3} />
              <button type="submit" className="w-full rounded-lg bg-primary py-2 font-medium text-primary-foreground">Submit Ticket</button>
            </form>
          </Card>
        </div>
      )}
    </div>
  );
}
