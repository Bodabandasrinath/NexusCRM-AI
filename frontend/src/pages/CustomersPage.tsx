import React, { useEffect, useState } from "react";
import { Eye, Plus, Search, X } from "lucide-react";
import { crmApi } from "@/services/api";
import { Badge, Card, ErrorBanner, LoadingState } from "@/components/ui";

export function CustomersPage() {
  const [rows, setRows] = useState<any[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [industry, setIndustry] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [showCreate, setShowCreate] = useState(false);
  const [profile, setProfile] = useState<any>(null);
  const [form, setForm] = useState({
    name: "",
    email: "",
    company: "",
    industry: "Technology",
    customer_type: "SMB",
    location: "New York, US",
  });

  const load = () => {
    setLoading(true);
    crmApi
      .getCustomers({ page, page_size: 15, search: search || undefined, industry: industry || undefined })
      .then((res) => {
        setRows(res.items || []);
        setTotal(res.total || 0);
      })
      .catch((err) => setError(err?.response?.data?.detail || "Failed to load customers."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, [page, industry]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await crmApi.createCustomer(form);
      setShowCreate(false);
      setForm({ name: "", email: "", company: "", industry: "Technology", customer_type: "SMB", location: "New York, US" });
      load();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Could not create customer.");
    }
  };

  const openProfile = async (id: number) => {
    try {
      const res = await crmApi.getCustomerProfile(id);
      setProfile(res);
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Could not load customer 360 profile.");
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Customers</h1>
          <p className="text-sm text-muted-foreground">
            {total.toLocaleString()} total customer accounts with RFM segmentation, CLV, and churn risk
          </p>
        </div>
        <button
          onClick={() => setShowCreate(true)}
          className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground"
        >
          <Plus className="h-4 w-4" />
          New Customer
        </button>
      </div>

      {error && <ErrorBanner message={error} />}

      <Card className="p-4">
        <div className="flex flex-wrap gap-3">
          <div className="relative flex-1 min-w-[220px]">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && load()}
              placeholder="Search name, email, company, or code..."
              className="w-full rounded-lg border border-border bg-background pl-9 pr-3 py-2 text-sm"
            />
          </div>
          <select
            value={industry}
            onChange={(e) => { setIndustry(e.target.value); setPage(1); }}
            className="rounded-lg border border-border bg-background px-3 py-2 text-sm"
          >
            <option value="">All Industries</option>
            {["Technology", "FinTech", "Healthcare", "E-Commerce", "Manufacturing", "Logistics", "Education"].map((ind) => (
              <option key={ind} value={ind}>{ind}</option>
            ))}
          </select>
          <button
            onClick={() => { setPage(1); load(); }}
            className="rounded-lg border border-border px-4 py-2 text-sm font-medium hover:bg-muted"
          >
            Search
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
                  <th className="px-4 py-3">Customer</th>
                  <th className="px-4 py-3">Industry / Type</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Revenue / CLV</th>
                  <th className="px-4 py-3">Segment</th>
                  <th className="px-4 py-3">Churn Risk</th>
                  <th className="px-4 py-3 text-right">360°</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {rows.map((c) => (
                  <tr key={c.id} className="hover:bg-muted/30">
                    <td className="px-4 py-3">
                      <p className="font-medium">{c.name}</p>
                      <p className="text-xs text-muted-foreground">{c.company} • {c.customer_code}</p>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <p>{c.industry}</p>
                      <p className="text-muted-foreground">{c.customer_type}</p>
                    </td>
                    <td className="px-4 py-3">
                      <Badge variant={c.status === "active" ? "success" : c.status === "churned_confirmed" ? "danger" : "warning"}>
                        {c.status}
                      </Badge>
                    </td>
                    <td className="px-4 py-3 text-xs">
                      <p className="font-medium">${Number(c.total_revenue || 0).toLocaleString()}</p>
                      {c.clv_predicted != null && (
                        <p className="text-muted-foreground">CLV: ${Number(c.clv_predicted).toLocaleString()} ({c.clv_tier})</p>
                      )}
                    </td>
                    <td className="px-4 py-3 text-xs">{c.segment_name || "Unassigned"}</td>
                    <td className="px-4 py-3">
                      {c.churn_risk_category ? (
                        <Badge variant={c.churn_risk_category === "High Risk" ? "danger" : c.churn_risk_category === "Medium Risk" ? "warning" : "success"}>
                          {c.churn_risk_category} ({Math.round((c.churn_probability || 0) * 100)}%)
                        </Badge>
                      ) : (
                        <span className="text-xs text-muted-foreground">—</span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <button
                        onClick={() => openProfile(c.id)}
                        className="inline-flex items-center gap-1 rounded-md border border-border px-2.5 py-1 text-xs hover:bg-muted"
                      >
                        <Eye className="h-3.5 w-3.5" />
                        Profile
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="flex items-center justify-between border-t border-border px-4 py-3 text-xs text-muted-foreground">
            <span>Page {page} • Showing {rows.length} of {total.toLocaleString()}</span>
            <div className="flex gap-2">
              <button disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="rounded border border-border px-3 py-1 disabled:opacity-40">Prev</button>
              <button disabled={rows.length < 15} onClick={() => setPage((p) => p + 1)} className="rounded border border-border px-3 py-1 disabled:opacity-40">Next</button>
            </div>
          </div>
        </Card>
      )}

      {/* Create Modal */}
      {showCreate && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <Card className="w-full max-w-md p-6">
            <div className="mb-4 flex items-center justify-between">
              <h2 className="text-base font-semibold">Add New Customer</h2>
              <button onClick={() => setShowCreate(false)}><X className="h-4 w-4" /></button>
            </div>
            <form onSubmit={handleCreate} className="space-y-3 text-sm">
              <input required placeholder="Contact Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2" />
              <input required type="email" placeholder="Email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2" />
              <input required placeholder="Company Name" value={form.company} onChange={(e) => setForm({ ...form, company: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2" />
              <input required placeholder="Industry" value={form.industry} onChange={(e) => setForm({ ...form, industry: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2" />
              <select value={form.customer_type} onChange={(e) => setForm({ ...form, customer_type: e.target.value })} className="w-full rounded-lg border border-border bg-background px-3 py-2">
                <option value="Enterprise">Enterprise</option>
                <option value="Mid-Market">Mid-Market</option>
                <option value="SMB">SMB</option>
                <option value="Startup">Startup</option>
              </select>
              <button type="submit" className="w-full rounded-lg bg-primary py-2 font-medium text-primary-foreground">Save Customer</button>
            </form>
          </Card>
        </div>
      )}

      {/* Customer 360 Profile Modal */}
      {profile && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <Card className="max-h-[85vh] w-full max-w-2xl overflow-y-auto p-6">
            <div className="mb-4 flex items-start justify-between border-b border-border pb-3">
              <div>
                <h2 className="text-lg font-semibold">{profile.customer.name} — {profile.customer.company}</h2>
                <p className="text-xs text-muted-foreground">
                  {profile.customer.customer_code} • {profile.customer.industry} • Revenue ${Number(profile.customer.total_revenue).toLocaleString()}
                </p>
              </div>
              <button onClick={() => setProfile(null)}><X className="h-5 w-5" /></button>
            </div>

            <div className="grid gap-4 sm:grid-cols-2">
              <div className="rounded-lg border border-border p-3 text-xs">
                <p className="font-semibold">Segmentation & CLV</p>
                <p className="mt-1">Segment: {profile.segment?.segment_name || "Unsegmented"}</p>
                <p>CLV Predicted: {profile.customer.clv_predicted ? `$${Number(profile.customer.clv_predicted).toLocaleString()}` : "Not run"}</p>
              </div>
              <div className="rounded-lg border border-border p-3 text-xs">
                <p className="font-semibold">Churn Prediction vs. Confirmed Status</p>
                {profile.churn_prediction ? (
                  <>
                    <p className="mt-1">
                      Risk: {profile.churn_prediction.risk_category} ({Math.round(profile.churn_prediction.churn_probability * 100)}%)
                    </p>
                    <p>Confirmed Churn: {profile.churn_prediction.is_confirmed_churn ? "Yes" : "No (Active Account)"}</p>
                  </>
                ) : (
                  <p className="mt-1 text-muted-foreground">No churn prediction scored yet.</p>
                )}
              </div>
            </div>

            <div className="mt-4 space-y-3 text-xs">
              <div>
                <p className="font-semibold">Recent Transactions ({profile.transactions.length})</p>
                {profile.transactions.slice(0, 5).map((t: any) => (
                  <div key={t.id} className="flex justify-between border-b border-border py-1.5">
                    <span>{t.transaction_code} ({t.status})</span>
                    <span className="font-medium">${Number(t.amount).toLocaleString()}</span>
                  </div>
                ))}
              </div>
              <div>
                <p className="font-semibold">Support Tickets ({profile.tickets.length})</p>
                {profile.tickets.slice(0, 5).map((t: any) => (
                  <div key={t.id} className="flex justify-between border-b border-border py-1.5">
                    <span>{t.ticket_code}: {t.subject}</span>
                    <Badge variant={t.status === "Open" ? "warning" : "neutral"}>{t.status}</Badge>
                  </div>
                ))}
              </div>
            </div>
          </Card>
        </div>
      )}
    </div>
  );
}
