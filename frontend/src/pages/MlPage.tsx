import React, { useEffect, useState } from "react";
import { AlertTriangle, Cpu, Play, RefreshCw } from "lucide-react";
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
import { Badge, Card, ErrorBanner, LoadingState } from "@/components/ui";

export function MlPage() {
  const [models, setModels] = useState<any[]>([]);
  const [segments, setSegments] = useState<any[]>([]);
  const [forecast, setForecast] = useState<any>(null);
  const [highRiskChurn, setHighRiskChurn] = useState<any>(null);
  const [anomalies, setAnomalies] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [busyTask, setBusyTask] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const [error, setError] = useState("");

  const loadAll = () => {
    setLoading(true);
    Promise.all([
      crmApi.getMlModels(),
      crmApi.getSegmentation(),
      crmApi.getSalesForecast(),
      crmApi.getHighRiskChurn(),
      crmApi.getAnomalies(),
    ])
      .then(([mRes, sRes, fRes, cRes, aRes]) => {
        setModels(mRes.models || []);
        setSegments(sRes.segments || []);
        setForecast(fRes);
        setHighRiskChurn(cRes);
        setAnomalies(aRes);
      })
      .catch((err) => setError(err?.response?.data?.detail || "Failed to load ML workspace."))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    loadAll();
  }, []);

  const runAction = async (label: string, fn: () => Promise<any>) => {
    setBusyTask(label);
    setError("");
    setStatusMsg("");
    try {
      await fn();
      setStatusMsg(`${label} completed and persisted to PostgreSQL & Model Registry.`);
      loadAll();
    } catch (err: any) {
      setError(err?.response?.data?.detail || `${label} failed.`);
    } finally {
      setBusyTask("");
    }
  };

  if (loading) return <LoadingState label="Loading ML Registry & Predictive Models..." />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Machine Learning & Model Registry</h1>
          <p className="text-sm text-muted-foreground">
            Train, evaluate, version, and run inference across Lead Scoring, Churn, Segmentation, Forecasting, CLV, NLP & Isolation Forest
          </p>
        </div>
        <button onClick={loadAll} className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3 py-2 text-xs font-medium hover:bg-muted">
          <RefreshCw className="h-3.5 w-3.5" /> Refresh
        </button>
      </div>

      {error && <ErrorBanner message={error} />}
      {statusMsg && <div className="rounded-lg border border-emerald-300 bg-emerald-50 px-4 py-2.5 text-xs text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300">{statusMsg}</div>}

      {/* Training & Inference Controls */}
      <Card className="p-4">
        <p className="mb-3 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
          Pipeline Triggers {busyTask ? `(Running: ${busyTask}...)` : ""}
        </p>
        <div className="flex flex-wrap gap-2">
          <button disabled={!!busyTask} onClick={() => runAction("Train Lead Scoring (LR/RF/XGB)", crmApi.trainLeadScoring)} className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-3 py-2 text-xs font-medium text-primary-foreground disabled:opacity-50">
            <Cpu className="h-3.5 w-3.5" /> Train Lead Scoring
          </button>
          <button disabled={!!busyTask} onClick={() => runAction("Score All Leads", crmApi.runLeadScoring)} className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3 py-2 text-xs font-medium hover:bg-muted">
            <Play className="h-3.5 w-3.5" /> Score Leads
          </button>
          <button disabled={!!busyTask} onClick={() => runAction("Train Churn Models (LR/RF/XGB)", crmApi.trainChurn)} className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-3 py-2 text-xs font-medium text-primary-foreground disabled:opacity-50">
            <Cpu className="h-3.5 w-3.5" /> Train Churn Prediction
          </button>
          <button disabled={!!busyTask} onClick={() => runAction("Score Churn Risk", crmApi.runChurn)} className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3 py-2 text-xs font-medium hover:bg-muted">
            <Play className="h-3.5 w-3.5" /> Run Churn Inference
          </button>
          <button disabled={!!busyTask} onClick={() => runAction("K-Means Segmentation", crmApi.runSegmentation)} className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3 py-2 text-xs font-medium hover:bg-muted">
            <Play className="h-3.5 w-3.5" /> Run K-Means (6 Segments)
          </button>
          <button disabled={!!busyTask} onClick={() => runAction("Sales Time-Series Forecast", crmApi.runSalesForecast)} className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3 py-2 text-xs font-medium hover:bg-muted">
            <Play className="h-3.5 w-3.5" /> Run Sales Forecast
          </button>
          <button disabled={!!busyTask} onClick={() => runAction("CLV Estimation", crmApi.runClv)} className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3 py-2 text-xs font-medium hover:bg-muted">
            <Play className="h-3.5 w-3.5" /> Predict CLV
          </button>
          <button disabled={!!busyTask} onClick={() => runAction("Feedback Sentiment NLP", crmApi.runSentiment)} className="inline-flex items-center gap-1.5 rounded-lg border border-border px-3 py-2 text-xs font-medium hover:bg-muted">
            <Play className="h-3.5 w-3.5" /> Analyze Sentiment
          </button>
        </div>
      </Card>

      {/* Segmentation & Forecasting Charts */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold">K-Means Customer Segments</h2>
            {segments[0]?.silhouette_score != null && (
              <Badge variant="info">Silhouette: {segments[0].silhouette_score}</Badge>
            )}
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={segments}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                <XAxis dataKey="segment_name" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="customer_count" fill="#6366f1" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </Card>

        <Card className="p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold">Sales Forecast: Actual vs Predicted</h2>
            {forecast?.algorithm && (
              <Badge variant="success">{forecast.algorithm} • RMSE: ${forecast.metrics?.rmse ?? 0}</Badge>
            )}
          </div>
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={forecast?.series || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                <XAxis dataKey="period" tick={{ fontSize: 10 }} />
                <YAxis tick={{ fontSize: 11 }} />
                <Tooltip />
                <Line type="monotone" dataKey="actual_revenue" stroke="#0f172a" strokeWidth={2} name="Actual" />
                <Line type="monotone" dataKey="predicted_revenue" stroke="#2563eb" strokeDasharray="4 4" strokeWidth={2} name="Predicted" />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </Card>
      </div>

      {/* Model Registry Table */}
      <Card className="p-5">
        <h2 className="mb-3 text-sm font-semibold">Model Registry & Evaluation Comparison</h2>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="border-b border-border text-muted-foreground uppercase">
              <tr>
                <th className="py-2 pr-3">Model Task</th>
                <th className="py-2 pr-3">Algorithm</th>
                <th className="py-2 pr-3">Version</th>
                <th className="py-2 pr-3">Metrics</th>
                <th className="py-2 pr-3">Status</th>
                <th className="py-2 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {models.map((m) => (
                <tr key={m.id}>
                  <td className="py-2.5 pr-3 font-medium">{m.model_name}</td>
                  <td className="py-2.5 pr-3">{m.algorithm}</td>
                  <td className="py-2.5 pr-3 text-muted-foreground">{m.version}</td>
                  <td className="py-2.5 pr-3">
                    {m.metrics?.roc_auc != null && `ROC-AUC ${m.metrics.roc_auc} • F1 ${m.metrics.f1_score} • Prec ${m.metrics.precision} • Rec ${m.metrics.recall}`}
                    {m.metrics?.silhouette_score != null && `Silhouette ${m.metrics.silhouette_score}`}
                    {m.metrics?.rmse != null && `RMSE ${m.metrics.rmse} • MAE ${m.metrics.mae}`}
                  </td>
                  <td className="py-2.5 pr-3">
                    <Badge variant={m.is_active ? "success" : "neutral"}>{m.is_active ? "Active" : "Archived"}</Badge>
                  </td>
                  <td className="py-2.5 text-right">
                    {!m.is_active && (
                      <button onClick={() => runAction(`Activate ${m.algorithm}`, () => crmApi.activateModel(m.id))} className="rounded border border-border px-2 py-1 hover:bg-muted">
                        Activate
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* High-Risk Churn Dashboard & Isolation Forest Anomalies */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card className="p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-sm font-semibold">High-Risk Churn Predictions (Active Accounts)</h2>
            <Badge variant="neutral">Confirmed Churned: {highRiskChurn?.confirmed_churn_count ?? 0}</Badge>
          </div>
          <div className="space-y-2.5 max-h-80 overflow-y-auto">
            {(highRiskChurn?.predictions || []).slice(0, 10).map((p: any) => (
              <div key={p.customer_id} className="rounded-lg border border-border p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{p.company} ({p.customer_code})</span>
                  <Badge variant={p.risk_category === "High Risk" ? "danger" : "warning"}>
                    {Math.round(p.churn_probability * 100)}% {p.risk_category}
                  </Badge>
                </div>
                {p.recommended_actions?.[0] && (
                  <p className="mt-1 text-muted-foreground">Action: {p.recommended_actions[0]}</p>
                )}
              </div>
            ))}
          </div>
        </Card>

        <Card className="p-5">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="flex items-center gap-1.5 text-sm font-semibold">
              <AlertTriangle className="h-4 w-4 text-amber-500" /> Isolation Forest Anomalies
            </h2>
            <Badge variant="warning">{anomalies?.total_anomalies ?? 0} detected</Badge>
          </div>
          <div className="space-y-2.5 max-h-80 overflow-y-auto">
            {(anomalies?.anomalies || []).map((a: any, i: number) => (
              <div key={i} className="rounded-lg border border-border p-3 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-semibold">{a.type} — {a.entity}</span>
                  <Badge variant={a.severity === "high" ? "danger" : "warning"}>{a.severity}</Badge>
                </div>
                <p className="mt-1 text-muted-foreground">{a.explanation}</p>
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
