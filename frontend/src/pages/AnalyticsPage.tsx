import React, { useEffect, useState } from "react";
import { Sparkles } from "lucide-react";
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
import { Badge, Card, ErrorBanner, KpiCard, LoadingState } from "@/components/ui";

export function AnalyticsPage() {
  const [bi, setBi] = useState<any>(null);
  const [eda, setEda] = useState<any>(null);
  const [cleanReports, setCleanReports] = useState<any[]>([]);
  const [filters, setFilters] = useState({ start_date: "", end_date: "", industry: "", lead_source: "", segment_name: "" });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = () => {
    setLoading(true);
    const cleanParams = Object.fromEntries(Object.entries(filters).filter(([, v]) => v !== ""));
    Promise.all([crmApi.getExecutiveBi(cleanParams), crmApi.getEda()])
      .then(([biRes, edaRes]) => {
        setBi(biRes);
        setEda(edaRes);
      })
      .catch((err) => setError(err?.response?.data?.detail || "Failed to load analytics."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    load();
  }, []);

  const handleClean = async () => {
    try {
      const res = await crmApi.runCleaningPipeline();
      setCleanReports(res.reports || []);
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Data cleaning pipeline failed.");
    }
  };

  if (loading) return <LoadingState label="Running Python EDA & Executive BI calculations..." />;
  if (error) return <ErrorBanner message={error} />;

  const corrKeys = Object.keys(eda?.correlation_matrix || {});

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Data Analytics & Executive BI</h1>
          <p className="text-sm text-muted-foreground">
            Filterable business intelligence, exploratory data analysis (EDA), and data cleaning pipeline
          </p>
        </div>
        <button onClick={handleClean} className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3 py-2 text-xs font-medium hover:bg-muted">
          <Sparkles className="h-3.5 w-3.5 text-primary" /> Run Data Cleaning Pipeline
        </button>
      </div>

      {/* Filters */}
      <Card className="p-4">
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-6">
          <input type="date" value={filters.start_date} onChange={(e) => setFilters({ ...filters, start_date: e.target.value })} className="rounded-lg border border-border bg-background px-3 py-2 text-xs" />
          <input type="date" value={filters.end_date} onChange={(e) => setFilters({ ...filters, end_date: e.target.value })} className="rounded-lg border border-border bg-background px-3 py-2 text-xs" />
          <select value={filters.industry} onChange={(e) => setFilters({ ...filters, industry: e.target.value })} className="rounded-lg border border-border bg-background px-3 py-2 text-xs">
            <option value="">All Industries</option>
            {["Technology", "FinTech", "Healthcare", "E-Commerce", "Manufacturing", "Logistics", "Education"].map((i) => <option key={i} value={i}>{i}</option>)}
          </select>
          <select value={filters.lead_source} onChange={(e) => setFilters({ ...filters, lead_source: e.target.value })} className="rounded-lg border border-border bg-background px-3 py-2 text-xs">
            <option value="">All Lead Sources</option>
            {["Inbound", "Referral", "Partner", "Webinar", "Paid Search", "LinkedIn", "Cold Outreach"].map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <select value={filters.segment_name} onChange={(e) => setFilters({ ...filters, segment_name: e.target.value })} className="rounded-lg border border-border bg-background px-3 py-2 text-xs">
            <option value="">All Segments</option>
            {["High-Value Customers", "Loyal Customers", "Potential Customers", "New Customers", "At-Risk Customers", "Low-Engagement Customers"].map((s) => <option key={s} value={s}>{s}</option>)}
          </select>
          <button onClick={load} className="rounded-lg bg-primary px-4 py-2 text-xs font-medium text-primary-foreground">Apply BI Filters</button>
        </div>
      </Card>

      {cleanReports.length > 0 && (
        <Card className="p-4">
          <h2 className="mb-2 text-sm font-semibold">Data Cleaning Pipeline Results (Raw -&gt; Processed)</h2>
          <div className="grid gap-3 md:grid-cols-3">
            {cleanReports.map((r) => (
              <div key={r.dataset_name} className="rounded-lg border border-border p-3 text-xs">
                <p className="font-semibold capitalize">{r.dataset_name}</p>
                <p>Raw Rows: {r.raw_rows} -&gt; Clean: {r.processed_rows}</p>
                <p>Duplicates Removed: {r.duplicates_removed} • Outliers Capped: {r.outliers_capped}</p>
                <p>Missing Values: {r.missing_values_before} -&gt; {r.missing_values_after}</p>
              </div>
            ))}
          </div>
        </Card>
      )}

      {/* Executive BI KPIs */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard label="Filtered Revenue" value={`$${Number(bi?.revenue?.total_revenue ?? 0).toLocaleString()}`} subtext={`MoM Growth: ${bi?.revenue?.mom_growth_pct ?? 0}%`} />
        <KpiCard label="Retention Rate" value={`${bi?.customers?.retention_rate_pct ?? 0}%`} subtext={`${bi?.customers?.confirmed_churn_count ?? 0} confirmed churned`} />
        <KpiCard label="Deal Win Rate" value={`${bi?.sales?.win_rate_pct ?? 0}%`} subtext={`${bi?.sales?.won_deals ?? 0} won / ${bi?.sales?.lost_deals ?? 0} lost`} />
        <KpiCard label="Avg Predicted CLV" value={`$${Number(bi?.customers?.avg_clv_predicted ?? 0).toLocaleString()}`} subtext={`${bi?.customers?.total_customers ?? 0} customers`} />
      </div>

      {/* Charts */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <h2 className="mb-4 text-sm font-semibold">Quarterly Revenue Trajectory</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={bi?.revenue?.quarterly_revenue || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                <XAxis dataKey="quarter" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Line type="monotone" dataKey="revenue" stroke="#2563eb" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-5">
          <h2 className="mb-4 text-sm font-semibold">Lead Conversion Rate by Source (%)</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={eda?.lead_conversion_by_source || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                <XAxis dataKey="lead_source" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="conversion_rate_pct" fill="#10b981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* EDA Profiling: Outliers, Missing Values, Correlation Matrix */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <h2 className="mb-3 text-sm font-semibold">EDA: Outlier & Data Quality Diagnostics</h2>
          <div className="space-y-3 text-xs">
            {(eda?.outliers || []).map((o: any) => (
              <div key={o.metric} className="rounded-lg border border-border p-3">
                <div className="flex items-center justify-between font-semibold">
                  <span>{o.metric}</span>
                  <Badge variant="warning">{o.iqr_outlier_count} IQR outliers</Badge>
                </div>
                <p className="mt-1 text-muted-foreground">
                  Q1: ${o.q1} • Median: ${o.median} • Q3: ${o.q3} • Z-score &gt; 3: {o.zscore_gt3_count}
                </p>
              </div>
            ))}
            <div className="rounded-lg border border-border p-3">
              <p className="font-semibold">Duplicate & Missing Summary</p>
              <p className="mt-1 text-muted-foreground">
                Duplicate customer emails: {eda?.duplicates?.customer_duplicate_emails ?? 0} • Lead duplicates: {eda?.duplicates?.lead_duplicate_emails ?? 0} • Columns with nulls: {(eda?.missing_values || []).length}
              </p>
            </div>
          </div>
        </Card>

        <Card className="p-5 overflow-x-auto">
          <h2 className="mb-3 text-sm font-semibold">EDA: RFM & Support Correlation Matrix</h2>
          {corrKeys.length > 0 && (
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-border text-muted-foreground">
                  <th className="py-1.5 pr-2">Feature</th>
                  {corrKeys.map((k) => <th key={k} className="px-2 py-1.5">{k.replace("_", " ")}</th>)}
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {corrKeys.map((rowK) => (
                  <tr key={rowK}>
                    <td className="py-1.5 pr-2 font-medium">{rowK}</td>
                    {corrKeys.map((colK) => (
                      <td key={colK} className="px-2 py-1.5">{eda.correlation_matrix[colK][rowK]}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </Card>
      </div>
    </div>
  );
}
