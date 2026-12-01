import React from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider, useAuth } from "@/contexts/AuthContext";
import { ThemeProvider } from "@/contexts/ThemeContext";
import { DashboardLayout } from "@/layouts/DashboardLayout";
import { LoadingState } from "@/components/ui";
import { LoginPage } from "@/pages/LoginPage";
import { OverviewPage } from "@/pages/OverviewPage";
import { CustomersPage } from "@/pages/CustomersPage";
import { LeadsPage } from "@/pages/LeadsPage";
import { PipelinePage } from "@/pages/PipelinePage";
import { ActivitiesPage } from "@/pages/ActivitiesPage";
import { TasksPage } from "@/pages/TasksPage";
import { TicketsPage } from "@/pages/TicketsPage";
import { AnalyticsPage } from "@/pages/AnalyticsPage";
import { MlPage } from "@/pages/MlPage";
import { AiAssistantPage } from "@/pages/AiAssistantPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { SettingsPage } from "@/pages/SettingsPage";

function ProtectedRoutes() {
  const { user, loading } = useAuth();
  if (loading) return <LoadingState label="Restoring secure session..." />;
  if (!user) return <LoginPage />;

  return (
    <Routes>
      <Route element={<DashboardLayout />}>
        <Route path="/" element={<OverviewPage />} />
        <Route path="/customers" element={<CustomersPage />} />
        <Route path="/leads" element={<LeadsPage />} />
        <Route path="/pipeline" element={<PipelinePage />} />
        <Route path="/activities" element={<ActivitiesPage />} />
        <Route path="/tasks" element={<TasksPage />} />
        <Route path="/tickets" element={<TicketsPage />} />
        <Route path="/analytics" element={<AnalyticsPage />} />
        <Route path="/ml" element={<MlPage />} />
        <Route path="/ai-assistant" element={<AiAssistantPage />} />
        <Route path="/reports" element={<ReportsPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <BrowserRouter>
          <ProtectedRoutes />
        </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  );
}
