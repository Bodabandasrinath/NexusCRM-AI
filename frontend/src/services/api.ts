import axios from "axios";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "/api";

export const api = axios.create({
  baseURL: API_BASE,
  headers: { "Content-Type": "application/json" },
});

api.interceptors.request.use((config) => {
  const token = localStorage.getItem("nexus_access_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

let isRefreshing = false;
let pendingQueue: Array<(token: string | null) => void> = [];

api.interceptors.response.use(
  (res) => res,
  async (error) => {
    const original = error.config;
    if (error.response?.status === 401 && !original._retry) {
      const refreshToken = localStorage.getItem("nexus_refresh_token");
      if (!refreshToken) {
        return Promise.reject(error);
      }
      if (isRefreshing) {
        return new Promise((resolve, reject) => {
          pendingQueue.push((newToken) => {
            if (!newToken) return reject(error);
            original.headers.Authorization = `Bearer ${newToken}`;
            resolve(api(original));
          });
        });
      }
      original._retry = true;
      isRefreshing = true;
      try {
        const res = await axios.post(`${API_BASE}/auth/refresh`, { refresh_token: refreshToken });
        const { access_token, refresh_token } = res.data;
        localStorage.setItem("nexus_access_token", access_token);
        localStorage.setItem("nexus_refresh_token", refresh_token);
        pendingQueue.forEach((cb) => cb(access_token));
        pendingQueue = [];
        original.headers.Authorization = `Bearer ${access_token}`;
        return api(original);
      } catch (err) {
        localStorage.removeItem("nexus_access_token");
        localStorage.removeItem("nexus_refresh_token");
        pendingQueue.forEach((cb) => cb(null));
        pendingQueue = [];
        return Promise.reject(err);
      } finally {
        isRefreshing = false;
      }
    }
    return Promise.reject(error);
  }
);

export interface UserProfile {
  id: number;
  email: string;
  full_name: string;
  is_active: boolean;
  role: { id: number; name: string; description?: string };
}

export const crmApi = {
  getDashboard: () => api.get("/dashboard/overview").then((r) => r.data),
  getRecommendations: () => api.get("/recommendations").then((r) => r.data),

  getCustomers: (params: Record<string, unknown>) =>
    api.get("/customers", { params }).then((r) => r.data),
  createCustomer: (data: Record<string, unknown>) =>
    api.post("/customers", data).then((r) => r.data),
  getCustomerProfile: (id: number) =>
    api.get(`/customers/${id}/profile`).then((r) => r.data),

  getLeads: (params: Record<string, unknown>) =>
    api.get("/leads", { params }).then((r) => r.data),
  createLead: (data: Record<string, unknown>) =>
    api.post("/leads", data).then((r) => r.data),
  updateLead: (id: number, data: Record<string, unknown>) =>
    api.put(`/leads/${id}`, data).then((r) => r.data),
  deleteLead: (id: number) => api.delete(`/leads/${id}`).then((r) => r.data),
  convertLead: (id: number) =>
    api.post(`/leads/${id}/convert`).then((r) => r.data),
  importLeadsCsv: (file: File) => {
    const form = new FormData();
    form.append("file", file);
    return api
      .post("/leads/import", form, { headers: { "Content-Type": "multipart/form-data" } })
      .then((r) => r.data);
  },

  getDeals: (params: Record<string, unknown>) =>
    api.get("/deals", { params }).then((r) => r.data),
  createDeal: (data: Record<string, unknown>) =>
    api.post("/deals", data).then((r) => r.data),
  moveDealStage: (id: number, stage: string, note?: string) =>
    api.patch(`/deals/${id}/stage`, { stage, note }).then((r) => r.data),
  getPipelineSummary: () =>
    api.get("/deals/pipeline-summary").then((r) => r.data),

  getActivities: (params: Record<string, unknown>) =>
    api.get("/activities", { params }).then((r) => r.data),
  createActivity: (data: Record<string, unknown>) =>
    api.post("/activities", data).then((r) => r.data),

  getTasks: (params: Record<string, unknown>) =>
    api.get("/tasks", { params }).then((r) => r.data),
  createTask: (data: Record<string, unknown>) =>
    api.post("/tasks", data).then((r) => r.data),
  updateTask: (id: number, data: Record<string, unknown>) =>
    api.put(`/tasks/${id}`, data).then((r) => r.data),

  getTickets: (params: Record<string, unknown>) =>
    api.get("/tickets", { params }).then((r) => r.data),
  createTicket: (data: Record<string, unknown>) =>
    api.post("/tickets", data).then((r) => r.data),
  updateTicket: (id: number, data: Record<string, unknown>) =>
    api.put(`/tickets/${id}`, data).then((r) => r.data),

  getEda: () => api.get("/analytics/eda").then((r) => r.data),
  runCleaningPipeline: () =>
    api.post("/analytics/clean-pipeline").then((r) => r.data),
  getExecutiveBi: (params: Record<string, unknown>) =>
    api.get("/analytics/executive-bi", { params }).then((r) => r.data),

  getMlModels: () => api.get("/ml/models").then((r) => r.data),
  activateModel: (id: number) =>
    api.post(`/ml/models/${id}/activate`).then((r) => r.data),
  trainLeadScoring: () => api.post("/ml/lead-scoring/train").then((r) => r.data),
  runLeadScoring: () => api.post("/ml/lead-scoring").then((r) => r.data),
  getLeadScoringSummary: () =>
    api.get("/ml/lead-scoring/summary").then((r) => r.data),
  trainChurn: () => api.post("/ml/churn-prediction/train").then((r) => r.data),
  runChurn: () => api.post("/ml/churn-prediction").then((r) => r.data),
  getHighRiskChurn: () =>
    api.get("/ml/churn-prediction/high-risk").then((r) => r.data),
  runSegmentation: () =>
    api.post("/ml/customer-segmentation/run").then((r) => r.data),
  getSegmentation: () =>
    api.get("/ml/customer-segmentation").then((r) => r.data),
  runSalesForecast: () =>
    api.post("/ml/sales-forecast/run").then((r) => r.data),
  getSalesForecast: () => api.get("/ml/sales-forecast").then((r) => r.data),
  runClv: () => api.post("/ml/clv/run").then((r) => r.data),
  runSentiment: () => api.post("/ml/sentiment/run").then((r) => r.data),
  getAnomalies: () => api.get("/ml/anomalies").then((r) => r.data),

  aiChat: (question: string) =>
    api.post("/ai/chat", { question }).then((r) => r.data),
  aiIngest: () => api.post("/ai/ingest").then((r) => r.data),
  aiHistory: () => api.get("/ai/history").then((r) => r.data),

  getUsers: () => api.get("/auth/users").then((r) => r.data),
  getRoles: () => api.get("/auth/roles").then((r) => r.data),
  updateUserRole: (userId: number, roleName: string, isActive?: boolean) =>
    api
      .patch(`/auth/users/${userId}/role`, { role_name: roleName, is_active: isActive })
      .then((r) => r.data),
  getAuditLogs: () => api.get("/auth/audit-logs").then((r) => r.data),
};
