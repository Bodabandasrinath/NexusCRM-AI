import React, { useEffect, useState } from "react";
import { Download } from "lucide-react";
import { crmApi } from "@/services/api";
import { Card, ErrorBanner, LoadingState } from "@/components/ui";

export function ReportsPage() {
  const [bi, setBi] = useState<any>(null);
  const [eda, setEda] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([crmApi.getExecutiveBi({}), crmApi.getEda()])
      .then(([biRes, edaRes]) => {
        setBi(biRes);
        setEda(edaRes);
      })
      .catch((err) => setError(err?.response?.data?.detail || "Failed to load reports."))
      .finally(() => setLoading(false));
  }, []);

  const exportJsonReport = () => {
    const payload = JSON.stringify({ generated_at: new Date().toISOString(), bi, eda }, null, 2);
    const blob = new Blob([payload], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "nexuscrm_executive_report.json";
    a.click();
    URL.revokeObjectURL(url);
  };

  if (loading) return <LoadingState />;
  if (error) return <ErrorBanner message={error} />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Executive Reports</h1>
          <p className="text-sm text-muted-foreground">Sales representative performance, industry profitability, and support SLAs</p>
        </div>
        <button onClick={exportJsonReport} className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-xs font-medium text-primary-foreground">
          <Download className="h-3.5 w-3.5" /> Download Executive Report
        </button>
      </div>

      <Card className="p-5">
        <h2 className="mb-3 text-sm font-semibold">Sales Representative Leaderboard</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border text-muted-foreground uppercase">
              <tr>
                <th className="py-2 pr-4">Representative</th>
                <th className="py-2 pr-4">Leads Assigned</th>
                <th className="py-2 pr-4">Converted Leads</th>
                <th className="py-2 pr-4">Won Deals</th>
                <th className="py-2 pr-4">Lost Deals</th>
                <th className="py-2 text-right">Won Revenue</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {(bi?.sales?.rep_performance || []).map((r: any) => (
                <tr key={r.rep_id}>
                  <td className="py-2.5 pr-4 font-medium">{r.rep_name}</td>
                  <td className="py-2.5 pr-4">{r.total_leads}</td>
                  <td className="py-2.5 pr-4">{r.converted_leads}</td>
                  <td className="py-2.5 pr-4">{r.won_deals}</td>
                  <td className="py-2.5 pr-4">{r.lost_deals}</td>
                  <td className="py-2.5 text-right font-semibold">${Number(r.won_revenue).toLocaleString()}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card className="p-5">
        <h2 className="mb-3 text-sm font-semibold">Industry Revenue & Retention Summary</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border text-muted-foreground uppercase">
              <tr>
                <th className="py-2 pr-4">Industry</th>
                <th className="py-2 pr-4">Customers</th>
                <th className="py-2 pr-4">Total Revenue</th>
                <th className="py-2 pr-4">Avg Revenue</th>
                <th className="py-2 text-right">Confirmed Churned</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {(eda?.industry_breakdown || []).map((row: any) => (
                <tr key={row.industry}>
                  <td className="py-2.5 pr-4 font-medium">{row.industry}</td>
                  <td className="py-2.5 pr-4">{row.customers}</td>
                  <td className="py-2.5 pr-4">${Number(row.total_revenue).toLocaleString()}</td>
                  <td className="py-2.5 pr-4">${Number(row.avg_revenue).toLocaleString()}</td>
                  <td className="py-2.5 text-right">{row.confirmed_churn_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}
