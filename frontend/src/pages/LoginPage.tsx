import React, { useState } from "react";
import { BrainCircuit } from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { api } from "@/services/api";
import { Card, ErrorBanner } from "@/components/ui";

function extractAuthError(err: any): string {
  const detail = err?.response?.data?.detail;
  if (typeof detail === "string" && detail.trim()) {
    return detail;
  }
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => (typeof item?.msg === "string" ? item.msg : null))
      .filter(Boolean);
    if (messages.length > 0) {
      return messages.join(" ");
    }
  }
  const status = err?.response?.status;
  if (!err?.response || (typeof status === "number" && status >= 500)) {
    return "Unable to reach the backend API server. Please confirm the backend is running.";
  }
  return "Authentication request failed.";
}

export function LoginPage() {
  const { login, register } = useAuth();
  const [mode, setMode] = useState<"login" | "register" | "forgot">("login");
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("superadmin@nexuscrm.ai");
  const [password, setPassword] = useState("NexusDemo123!");
  const [resetToken, setResetToken] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [infoMsg, setInfoMsg] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setInfoMsg("");
    setSubmitting(true);
    try {
      if (mode === "login") {
        await login(email, password);
      } else if (mode === "register") {
        await register(fullName, email, password);
      } else if (!resetToken) {
        const res = await api.post("/auth/forgot-password", { email });
        if (res.data.reset_token) {
          setResetToken(res.data.reset_token);
          setInfoMsg(`Reset token generated (dev mode): ${res.data.reset_token}`);
        } else {
          setInfoMsg(res.data.message);
        }
      } else {
        await api.post("/auth/reset-password", { token: resetToken, new_password: newPassword });
        setInfoMsg("Password updated. You can now sign in.");
        setMode("login");
        setResetToken("");
      }
    } catch (err: any) {
      setError(extractAuthError(err));
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-background p-4">
      <Card className="w-full max-w-md p-8">
        <div className="mb-6 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-primary text-primary-foreground">
            <BrainCircuit className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-xl font-semibold tracking-tight">NexusCRM AI</h1>
            <p className="text-xs text-muted-foreground">
              Intelligent CRM & Predictive Business Intelligence
            </p>
          </div>
        </div>

        <div className="mb-5 flex gap-2 border-b border-border pb-2 text-sm">
          <button
            type="button"
            onClick={() => { setMode("login"); setError(""); }}
            className={`rounded-md px-3 py-1 font-medium ${mode === "login" ? "bg-primary/10 text-primary" : "text-muted-foreground"}`}
          >
            Sign In
          </button>
          <button
            type="button"
            onClick={() => { setMode("register"); setError(""); }}
            className={`rounded-md px-3 py-1 font-medium ${mode === "register" ? "bg-primary/10 text-primary" : "text-muted-foreground"}`}
          >
            Register
          </button>
          <button
            type="button"
            onClick={() => { setMode("forgot"); setError(""); }}
            className={`rounded-md px-3 py-1 font-medium ${mode === "forgot" ? "bg-primary/10 text-primary" : "text-muted-foreground"}`}
          >
            Reset Password
          </button>
        </div>

        {error && <div className="mb-4"><ErrorBanner message={error} /></div>}
        {infoMsg && (
          <div className="mb-4 rounded-lg border border-blue-300 bg-blue-50 px-3 py-2 text-xs text-blue-800 dark:border-blue-800 dark:bg-blue-950/40 dark:text-blue-200">
            {infoMsg}
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === "register" && (
            <div>
              <label className="mb-1 block text-xs font-medium">Full Name</label>
              <input
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                placeholder="Jordan Taylor"
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              />
            </div>
          )}

          <div>
            <label className="mb-1 block text-xs font-medium">Work Email</label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
            />
          </div>

          {mode !== "forgot" && (
            <div>
              <label className="mb-1 block text-xs font-medium">Password</label>
              <input
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-primary"
              />
            </div>
          )}

          {mode === "forgot" && resetToken && (
            <>
              <div>
                <label className="mb-1 block text-xs font-medium">Reset Token</label>
                <input
                  type="text"
                  required
                  value={resetToken}
                  onChange={(e) => setResetToken(e.target.value)}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium">New Password</label>
                <input
                  type="password"
                  required
                  minLength={8}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  className="w-full rounded-lg border border-border bg-background px-3 py-2 text-sm"
                />
              </div>
            </>
          )}

          <button
            type="submit"
            disabled={submitting}
            className="w-full rounded-lg bg-primary px-4 py-2.5 text-sm font-medium text-primary-foreground hover:opacity-90 disabled:opacity-50"
          >
            {submitting
              ? "Please wait..."
              : mode === "login"
              ? "Sign In"
              : mode === "register"
              ? "Create Account"
              : resetToken
              ? "Confirm New Password"
              : "Send Reset Token"}
          </button>
        </form>

        <div className="mt-6 border-t border-border pt-4">
          <p className="mb-2 text-[11px] font-medium uppercase tracking-wider text-muted-foreground">
            Quick Demo Accounts (Password: NexusDemo123!)
          </p>
          <div className="flex flex-wrap gap-1.5">
            {[
              ["Super Admin", "superadmin@nexuscrm.ai"],
              ["Sales Manager", "manager@nexuscrm.ai"],
              ["Sales Rep", "rep1@nexuscrm.ai"],
              ["Support", "support1@nexuscrm.ai"],
              ["Analyst", "analyst@nexuscrm.ai"],
            ].map(([label, addr]) => (
              <button
                key={addr}
                type="button"
                onClick={() => {
                  setMode("login");
                  setEmail(addr);
                  setPassword("NexusDemo123!");
                }}
                className="rounded-md border border-border px-2 py-1 text-[11px] hover:bg-muted"
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      </Card>
    </div>
  );
}
