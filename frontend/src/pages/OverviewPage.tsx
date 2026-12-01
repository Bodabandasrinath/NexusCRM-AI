import React, { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  Bell,
  Briefcase,
  CheckCircle2,
  Clock,
  DollarSign,
  LifeBuoy,
  Sparkles,
  Target,
  TrendingUp,
  Users,
} from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { crmApi } from "@/services/api";
import { Badge, Card, ErrorBanner, KpiCard, LoadingState } from "@/components/ui";

export function OverviewPage() {
  const [data, setData] = useState<any>(null);
  const [recs, setRecs] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    Promise.all([crmApi.getDashboard(), crmApi.getRecommendations()])
      .then(([dash, recRes]) => {
        setData(dash);
        setRecs(recRes.recommendations || []);
      })
      .catch((err) => setError(err?.response?.data?.detail || "Failed to load dashboard overview."))
      .finally(() => setLoading(false));
  }, []);

  if (loading) return <LoadingState />;
  if (error) return <ErrorBanner message={error} />;

  const kpis = data?.kpis || {};
  const charts = data?.charts || {};

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Executive Overview</h1>
          <p className="text-sm text-muted-foreground">
            Live operational CRM metrics & AI business intelligence derived directly from PostgreSQL
          </p>
        </div>
        <Link
          to="/ai-assistant"
          className="inline-flex items-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground hover:opacity-90"
        >
          <Sparkles className="h-4 w-4" />
          Ask AI Assistant
        </Link>
      </div>

      {/* 8 KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          label="Total Customers"
          value={(kpis.total_customers ?? 0).toLocaleString()}
          icon={<Users className="h-5 w-5" />}
        />
        <KpiCard
          label="Total Leads"
          value={(kpis.total_leads ?? 0).toLocaleString()}
          icon={<Target className="h-5 w-5" />}
        />
        <KpiCard
          label="Total Deals"
          value={(kpis.total_deals ?? 0).toLocaleString()}
          icon={<Briefcase className="h-5 w-5" />}
        />
        <KpiCard
          label="Total Revenue"
          value={`$${Number(kpis.total_revenue ?? 0).toLocaleString(undefined, { maximumFractionDigits: 0 })}`}
          icon={<DollarSign className="h-5 w-5" />}
        />
        <KpiCard
          label="Active Opportunities"
          value={(kpis.active_opportunities ?? 0).toLocaleString()}
          icon={<TrendingUp className="h-5 w-5" />}
        />
        <KpiCard
          label="Lead Conversion Rate"
          value={`${kpis.conversion_rate_pct ?? 0}%`}
          icon={<CheckCircle2 className="h-5 w-5" />}
        />
        <KpiCard
          label="Pending Follow-ups"
          value={(kpis.pending_follow_ups ?? 0).toLocaleString()}
          icon={<Clock className="h-5 w-5" />}
        />
        <KpiCard
          label="Open Support Tickets"
          value={(kpis.open_support_tickets ?? 0).toLocaleString()}
          icon={<LifeBuoy className="h-5 w-5" />}
        />
      </div>

      {/* Charts Grid */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <h2 className="mb-4 text-sm font-semibold">Monthly Revenue</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={charts.monthly_revenue || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Area type="monotone" dataKey="revenue" stroke="#2563eb" fill="#2563eb" fillOpacity={0.18} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-5">
          <h2 className="mb-4 text-sm font-semibold">Lead Conversion Funnel</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.lead_conversion || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                <XAxis dataKey="status" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#0ea5e9" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-5">
          <h2 className="mb-4 text-sm font-semibold">Sales Pipeline Value by Stage</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={charts.sales_pipeline || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                <XAxis dataKey="stage" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="value" fill="#10b981" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-5">
          <h2 className="mb-4 text-sm font-semibold">Customer Acquisition Growth</h2>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={charts.customer_growth || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                <XAxis dataKey="month" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Area type="monotone" dataKey="new_customers" stroke="#8b5cf6" fill="#8b5cf6" fillOpacity={0.18} />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Recommendations + Operations */}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="p-5 lg:col-span-1">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <AlertTriangle className="h-4 w-4 text-amber-500" />
              AI Recommendations
            </h2>
            <Badge variant="info">{recs.length}</Badge>
          </div>
          <div className="space-y-3">
            {recs.length === 0 ? (
              <p className="text-xs text-muted-foreground">No critical recommendations right now.</p>
            ) : (
              recs.slice(0, 5).map((r) => (
                <Link
                  key={r.id}
                  to={r.action_route}
                  className="block rounded-lg border border-border p-3 hover:bg-muted/50"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-semibold">{r.title}</span>
                    <Badge variant={r.priority === "critical" ? "danger" : r.priority === "high" ? "warning" : "info"}>
                      {r.priority}
                    </Badge>
                  </div>
                  <p className="mt-1 text-xs text-muted-foreground">{r.recommended_action}</p>
                </Link>
              ))
            )}
          </div>
        </Card>

        <Card className="p-5">
          <h2 className="mb-3 text-sm font-semibold">Recent Activities</h2>
          <div className="space-y-2.5">
            {(data?.recent_activities || []).slice(0, 6).map((a: any) => (
              <div key={a.id} className="flex items-start justify-between border-b border-border pb-2 text-xs last:border-0">
                <div>
                  <p className="font-medium">{a.subject}</p>
                  <p className="text-muted-foreground capitalize">{a.activity_type.replace("_", " ")} • {a.outcome || "Logged"}</p>
                </div>
                <span className="text-[11px] text-muted-foreground">
                  {new Date(a.occurred_at).toLocaleDateString()}
                </span>
              </div>
            ))}
          </div>
        </Card>

        <Card className="p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-sm font-semibold">
              <Bell className="h-4 w-4 text-primary" />
              Tasks & Priority Alerts
            </h2>
          </div>
          <div className="space-y-2.5">
            {(data?.notifications || []).slice(0, 3).map((n: any) => (
              <div key={`n-${n.id}`} className="rounded-lg bg-muted/60 p-2.5 text-xs">
                <p className="font-semibold">{n.title}</p>
                <p className="mt-0.5 text-muted-foreground">{n.message}</p>
              </div>
            ))}
            {(data?.upcoming_tasks || []).slice(0, 4).map((t: any) => (
              <div key={`t-${t.id}`} className="flex items-center justify-between border-b border-border pb-2 text-xs last:border-0">
                <span className="font-medium">{t.title}</span>
                <Badge variant={t.priority === "high" ? "danger" : "neutral"}>{t.priority}</Badge>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
