import React, { useEffect, useRef, useState } from "react";
import { ArrowRightCircle, Brain, Download, Plus, Search, Upload, X } from "lucide-react";
import { crmApi } from "@/services/api";
import { Badge, Card, ErrorBanner, LoadingState } from "@/components/ui";

export function LeadsPage() {
  const [rows, setRows] = useState<any[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);
  const [form, setForm] = useState({
    full_name: "",
    email: "",
    company_name: "",
    industry: "Technology",
    company_size: "51-200",
    lead_source: "Inbound",
    budget: "15000",
  });

  const load = () => {
    setLoading(true);
    crmApi
      .getLeads({ page, page_size: 15, search: search || undefined, status: statusFilter || undefined })
      .then((res) => {
        setRows(res.items || []);
        setTotal(res.total || 0);
      })
      .catch((err) => setError(err?.response?.data?.detail || "Failed to load leads."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [page, statusFilter]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await crmApi.createLead({ ...form, budget: Number(form.budget) || 0 });
      setShowCreate(false);
      load();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Failed to create lead.");
    }
  };

  const handleConvert = async (id: number) => {
    try {
      const res = await crmApi.convertLead(id);
      setNotice(`Lead converted to Customer #${res.customer_id} and Pipeline Deal #${res.deal_id}.`);
      load();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Failed to convert lead.");
    }
  };

  const handleScoreAll = async () => {
    try {
      const res = await crmApi.runLeadScoring();
      setNotice(`Scored ${res.scored} leads using ${res.algorithm} (${res.model_version}).`);
      load();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Train the Lead Scoring model first in Machine Learning.");
    }
  };

  const handleCsvImport = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const res = await crmApi.importLeadsCsv(file);
      setNotice(`Imported ${res.imported} leads from CSV.`);
      load();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "CSV import failed.");
    }
  };

  const handleExportCsv = async () => {
    const token = localStorage.getItem("nexus_access_token");
    const res = await fetch("/api/leads/export", { headers: { Authorization: `Bearer ${token}` } });
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "nexuscrm_leads.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Leads</h1>
          <p className="text-sm text-muted-foreground">
            {total.toLocaleString()} leads with ML conversion probabilities, CSV import/export, and conversion
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <input ref={fileRef} type="file" accept=".csv" className="hidden" onChange={handleCsvImport} />
          <button onClick={() => fileRef.current?.click()} className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3 py-2 text-xs font-medium hover:bg-muted">
            <Upload className="h-3.5 w-3.5" /> Import CSV
          </button>
          <button onClick={handleExportCsv} className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3 py-2 text-xs font-medium hover:bg-muted">
            <Download className="h-3.5 w-3.5" /> Export CSV
          </button>
          <button onClick={handleScoreAll} className="inline-flex items-center gap-1.5 rounded-lg border border-primary/40 bg-primary/10 px-3 py-2 text-xs font-medium text-primary hover:bg-primary/20">
            <Brain className="h-3.5 w-3.5" /> Score Leads
          </button>
          <button onClick={() => setShowCreate(true)} className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-xs font-medium text-primary-foreground">
            <Plus className="h-4 w-4" /> New Lead
          </button>
        </div>
      </div>

      {error && <ErrorBanner message={error} />}
      {notice && <div className="rounded-lg border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300">{notice}</div>}

      <Card className="p-4">
        <div className="flex flex-wrap gap-3">
          <div className="relative flex-1 min-w-[220px]">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && load()}
              placeholder="Search lead name, company, email..."
              className="w-full rounded-lg border border-border bg-background pl-9 pr-3 py-2 text-sm"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
            className="rounded-lg border border-border bg-background px-3 py-2 text-sm"
          >
            <option value="">All Statuses</option>
            {["New", "Contacted", "Qualified", "Proposal", "Negotiation", "Converted", "Lost"].map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>
          <button onClick={() => { setPage(1); load(); }} className="rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-muted">
            Filter
          </button>
        </div>
      </Card>

      {loading ? (
        <LoadingState />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-border bg-muted/40 text-xs uppercase text-muted-foreground">
                <tr>
                  <th className="px-4 py-3">Lead</th>
                  <th className="px-4 py-3">Source / Industry</th>
                  <th className="px-4 py-3">Budget</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">ML Score</th>
                  <th className="px-4 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {rows.map((l) => (
                  <tr key={l.id} className="hover:bg-muted/30">
                    <td className="px-4 py-3">
                      <p className="font-medium">{l.full_name}</p>
                      <p className="text-xs text-muted-foreground">{l.company_name || "Independent"} • {l.lead_code}</p>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <p>{l.lead_source}</p>
                      <p className="text-muted-foreground">{l.industry || "Unknown"}</p>
                    </td>
                    <td className="px-4 py-3 text-xs font-medium">
                      {l.budget ? `$${Number(l.budget).toLocaleString()}` : "—"}
                    </td>
                    <td className="px-4 py-3">
                      <Badge variant={l.status === "Converted" ? "success" : l.status === "Lost" ? "danger" : "info"}>
                        {l.status}
                      </Badge>
                    </td>
                    <td className="px-4 py-3">
                      {l.conversion_probability != null ? (
                        <Badge variant={l.lead_category === "Hot" ? "danger" : l.lead_category === "Warm" ? "warning" : "neutral"}>
                          {l.lead_category} ({l.conversion_probability}%)
                        </Badge>
                      ) : (
                        <span className="text-xs text-muted-foreground">Unscored</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right">
                      {l.status !== "Converted" && (
                        <button
                          onClick={() => handleConvert(l.id)}
                          className="inline-flex items-center gap-1 rounded-md border border-border px-2.5 py-1 text-xs hover:bg-muted"
                        >
                          <ArrowRightCircle className="h-3.5 w-3.5 text-emerald-600" />
                          Convert
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between border-t border-border px-4 py-3 text-xs text-muted-foreground">
            <span>Page {page} • {total.toLocaleString()} total leads</span>
            <div className="flex gap-2">
              <button disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="rounded border border-border px-3 py-1 disabled:opacity-40">Prev</button>
              <button disabled={rows.length < 15} onClick={() => setPage((p) => p + 1)} className="rounded border border-border px-3 py-1 disabled:opacity-40">Next</button>
            </div>
          </div>
        </Card>
      )}

      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <Card className="w-full max-w-md p-6">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-base font-semibold">Create New Lead</h2>
              <button onClick={() => setShowCreate(false)}><X className="h-4 w-4" /></button>
            </div>
            <form onSubmit={handleCreate} className="space-y-3 text-sm">
              <input required placeholder="Full Name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2" />
              <input type="email" placeholder="Email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2" />
              <input placeholder="Company Name" value={form.company_name} onChange={(e) => setForm({ ...form, company_name: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2" />
              <div className="grid grid-cols-2 gap-2">
                <input placeholder="Industry" value={form.industry} onChange={(e) => setForm({ ...form, industry: e.target.value })} className="rounded-lg border border-border bg-background px-3 py-2" />
                <input placeholder="Source" value={form.lead_source} onChange={(e) => setForm({ ...form, lead_source: e.target.value })} className="rounded-lg border border-border bg-background px-3 py-2" />
              </div>
              <input type="number" placeholder="Budget (USD)" value={form.budget} onChange={(e) => setForm({ ...form, budget: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2" />
              <button type="submit" className="w-full rounded-lg bg-primary py-2 font-medium text-primary-foreground">Create Lead</button>
            </form>
          </Card>
        </div>
      )}
    </div>
  );
}
