import React, { useEffect, useState } from "react";
import { ShieldCheck } from "lucide-react";
import { useAuth } from "@/contexts/AuthContext";
import { useTheme } from "@/contexts/ThemeContext";
import { crmApi } from "@/services/api";
import { Badge, Card, ErrorBanner, LoadingState } from "@/components/ui";

export function SettingsPage() {
  const { user } = useAuth();
  const { theme, toggleTheme } = useTheme();
  const [users, setUsers] = useState<any[]>([]);
  const [roles, setRoles] = useState<any[]>([]);
  const [logs, setLogs] = useState<any[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const isAdmin = user?.role?.name === "Super Admin" || user?.role?.name === "Admin";

  const load = async () => {
    setLoading(true);
    try {
      const roleList = await crmApi.getRoles();
      setRoles(roleList);
      if (isAdmin || user?.role?.name === "Sales Manager") {
        setUsers(await crmApi.getUsers());
      }
      if (isAdmin) {
        setLogs(await crmApi.getAuditLogs());
      }
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Could not load settings.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleRoleChange = async (userId: number, roleName: string) => {
    setNotice("");
    setError("");
    try {
      await crmApi.updateUserRole(userId, roleName);
      setNotice("User role updated.");
      load();
    } catch (err: any) {
      setError(err?.response?.data?.detail || "Role update denied.");
    }
  };

  if (loading) return <LoadingState />;

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Settings & RBAC Administration</h1>
        <p className="text-sm text-muted-foreground">Account preferences, role-based access control, and immutable audit logs</p>
      </div>

      {error && <ErrorBanner message={error} />}
      {notice && <div className="rounded-lg border border-emerald-300 bg-emerald-50 px-4 py-2 text-xs text-emerald-800 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-300">{notice}</div>}

      <Card className="p-5 flex items-center justify-between">
        <div>
          <p className="text-sm font-semibold">Interface Appearance</p>
          <p className="text-xs text-muted-foreground">Current theme: {theme}</p>
        </div>
        <button onClick={toggleTheme} className="rounded-lg border border-border px-4 py-2 text-xs font-medium hover:bg-muted">
          Switch to {theme === "light" ? "Dark" : "Light"} Theme
        </button>
      </Card>

      {users.length > 0 && (
        <Card className="p-5">
          <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold">
            <ShieldCheck className="h-4 w-4 text-primary" /> Platform Users & Roles
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-border text-muted-foreground uppercase">
                <tr>
                  <th className="py-2 pr-4">User</th>
                  <th className="py-2 pr-4">Email</th>
                  <th className="py-2 pr-4">Current Role</th>
                  {isAdmin && <th className="py-2 text-right">Assign Role</th>}
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {users.map((u) => (
                  <tr key={u.id}>
                    <td className="py-2.5 pr-4 font-medium">{u.full_name}</td>
                    <td className="py-2.5 pr-4 text-muted-foreground">{u.email}</td>
                    <td className="py-2.5 pr-4"><Badge variant="info">{u.role.name}</Badge></td>
                    {isAdmin && (
                      <td className="py-2.5 text-right">
                        <select
                          value={u.role.name}
                          onChange={(e) => handleRoleChange(u.id, e.target.value)}
                          className="rounded border border-border bg-background px-2 py-1 text-xs"
                        >
                          {roles.map((r) => <option key={r.id} value={r.name}>{r.name}</option>)}
                        </select>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      {logs.length > 0 && (
        <Card className="p-5">
          <h2 className="mb-3 text-sm font-semibold">Recent Security Audit Logs</h2>
          <div className="max-h-72 overflow-y-auto space-y-2 text-xs">
            {logs.slice(0, 25).map((l) => (
              <div key={l.id} className="flex items-center justify-between border-b border-border pb-2">
                <span><Badge variant="neutral">{l.action}</Badge> {l.resource_type} {l.resource_id ? `#${l.resource_id}` : ""}</span>
                <span className="text-muted-foreground">{new Date(l.created_at).toLocaleString()}</span>
              </div>
            ))}
          </div>
        </Card>
      )}
    </div>
  );
}
