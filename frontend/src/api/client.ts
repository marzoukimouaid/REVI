import axios from "axios";

let authToken: string | undefined;
let refreshHandler: (() => Promise<string | null>) | null = null;
let clearHandler: (() => void) | null = null;

export function setAuthToken(token?: string) {
  authToken = token;
}

export function registerAuthHandlers(handlers: {
  refresh: () => Promise<string | null>;
  clear: () => void;
}) {
  refreshHandler = handlers.refresh;
  clearHandler = handlers.clear;
}

const client = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "",
  withCredentials: true
});

client.interceptors.request.use((config) => {
  if (config.headers && "x-skip-auth" in config.headers) {
    delete config.headers["x-skip-auth"];
    return config;
  }
  if (authToken && !config.headers.Authorization) {
    config.headers.Authorization = `Bearer ${authToken}`;
  }
  return config;
});

client.interceptors.response.use(
  (response) => response,
  async (error) => {
    const url = String(error.config?.url ?? "");
    if (error.response?.status !== 401) {
      return Promise.reject(error);
    }

    if (url.includes("/auth/refresh")) {
      clearHandler?.();
      return Promise.reject(error);
    }

    if (error.config && error.config._retry) {
      return Promise.reject(error);
    }
    if (error.config) {
      error.config._retry = true;
    }

    if (!refreshHandler) {
      clearHandler?.();
      return Promise.reject(error);
    }

    try {
      const refreshedToken = await refreshHandler();
      if (refreshedToken) {
        authToken = refreshedToken;
        error.config.headers.Authorization = `Bearer ${refreshedToken}`;
        return client.request(error.config);
      }
    } catch {
      clearHandler?.();
    }

    return Promise.reject(error);
  }
);

export default client;
