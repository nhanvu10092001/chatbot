import axios from "axios";

const API_BASE = import.meta.env.VITE_API_URL || "http://localhost:8000";

const api = axios.create({ baseURL: API_BASE });

// Attach JWT token to every request
api.interceptors.request.use((config) => {
  const token = localStorage.getItem("access_token");
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

// Redirect to login on 401
api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response?.status === 401 && window.location.pathname !== "/sign-in") {
      localStorage.removeItem("access_token");
      window.location.href = "/sign-in";
    }
    return Promise.reject(err);
  }
);

export const authApi = {
  login: (data) => api.post("/auth/login", data),
  register: (data) => api.post("/auth/register", data),
  getMe: () => api.get("/auth/me"),
  listAccounts: () => api.get("/auth/accounts"),
  getAccount: (id) => api.get(`/auth/accounts/${id}`),
  updateAccount: (id, data) => api.put(`/auth/accounts/${id}`, data),
  changePassword: (id, data) => api.put(`/auth/accounts/${id}/change_password`, data),
  getSettings: () => api.get("/auth/settings"),
  updateSettings: (data) => api.put("/auth/settings", data),
  deleteAccount: (id) => api.delete(`/auth/accounts/${id}`),
};

export default api;
