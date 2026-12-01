import React, { useEffect, useState } from "react";
import { Plus, X } from "lucide-react";
import { crmApi } from "@/services/api";
import { Badge, Card, ErrorBanner, LoadingState } from "@/components/ui";

const STAGES = ["New Lead", "Qualified", "Proposal Sent", "Negotiation", "Closed Won", "Closed Lost"];

export function PipelinePage() {
  const [deals, setDeals] = useState<any[]>([]);
  const [summary, setSummary] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [dragDealId, setDragDealId] = useState<number | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({ title: "", stage: "New Lead", value: "10000" });

  const load = () => {
    setLoading(true);
    Promise.all([crmApi.getDeals({ page: 1, page_size: 100 }), crmApi.getPipelineSummary()])
      .then(([dealsRes, sumRes]) => {
        setDeals(dealsRes.items || []);
        setSummary(sumRes.stages || []);
      })
      .catch((err) => setError(err?.response?.data?.detail || "Failed to load sales pipeline."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const handleDrop = async (targetStage: string) => {
    if (dragDealId == null) return;
    try {
      await crmApi.moveDealStage(dragDealId, targetStage, `Moved via Kanban to ${targetStage}`);
      setDragDealId(null);
      load();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Failed to move deal stage.");
    }
  };

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await crmApi.createDeal({ ...form, value: Number(form.value) || 0 });
      setShowCreate(false);
      setForm({ title: "", stage: "New Lead", value: "10000" });
      load();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Failed to create deal.");
    }
  };

  if (loading) return <LoadingState />;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Sales Pipeline</h1>
          <p className="text-sm text-muted-foreground">
            Drag and drop deals between stages to update win probability and revenue projections
          </p>
        </div>
        <button
          onClick={() => setShowCreate(true)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground"
        >
          <Plus className="h-4 w-4" /> New Deal
        </button>
      </div>

      {error && <ErrorBanner message={error} />}

      {/* Kanban Board */}
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-6">
        {STAGES.map((stage) => {
          const stageSum = summary.find((s) => s.stage === stage);
          const stageDeals = deals.filter((d) => d.stage === stage);
          return (
            <div
              key={stage}
              onDragOver={(e) => e.preventDefault()}
              onDrop={() => handleDrop(stage)}
              className="flex min-h-[420px] flex-col rounded-xl border border-border bg-muted/30 p-3"
            >
              <div className="mb-3 border-b border-border pb-2">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold">{stage}</span>
                  <Badge variant="neutral">{stageSum?.deal_count ?? stageDeals.length}</Badge>
                </div>
                <p className="mt-1 text-[11px] text-muted-foreground">
                  ${Number(stageSum?.total_value ?? 0).toLocaleString()}
                </p>
              </div>

              <div className="space-y-2.5">
                {stageDeals.slice(0, 15).map((d) => (
                  <Card
                    key={d.id}
                    className="cursor-grab p-3 transition hover:border-primary/60"
                  >
                    <div
                      draggable
                      onDragStart={() => setDragDealId(d.id)}
                    >
                      <p className="text-xs font-semibold leading-snug">{d.title}</p>
                      <p className="mt-1 text-[11px] text-muted-foreground">{d.deal_code}</p>
                      <div className="mt-2 flex items-center justify-between text-xs">
                        <span className="font-semibold text-primary">
                          ${Number(d.value).toLocaleString()}
                        </span>
                        <span className="text-[11px] text-muted-foreground">{d.probability}%</span>
                      </div>
                    </div>
                  </Card>
                ))}
              </div>
            </div>
          );
        })}
      </div>

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <Card className="w-full max-w-md p-6">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-base font-semibold">Create Pipeline Deal</h2>
              <button onClick={() => setShowCreate(false)}><X className="h-4 w-4" /></button>
            </div>
            <form onSubmit={handleCreate} className="space-y-3 text-sm">
              <input required placeholder="Deal Title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2" />
              <select value={form.stage} onChange={(e) => setForm({ ...form, stage: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2">
                {STAGES.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
              <input required type="number" placeholder="Value (USD)" value={form.value} onChange={(e) => setForm({ ...form, value: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2" />
              <button type="submit" className="w-full rounded-lg bg-primary py-2 font-medium text-primary-foreground">Save Deal</button>
            </form>
          </Card>
        </div>
      )}
    </div>
  );
}
