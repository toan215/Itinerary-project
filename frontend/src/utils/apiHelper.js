import axios from "axios";
import { baseUrl } from "./constants";
import { toApiError } from "./apiError";
import useAuthStore from "../stores/useAuthStore";

const api = axios.create({
  baseURL: baseUrl,
  headers: {
    "Content-Type": "application/json",
  },
});

// Read the token on every request so signing in or out applies immediately
api.interceptors.request.use((config) => {
  const token = localStorage.getItem("jwt_token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// An expired or foreign token would make every call fail, including guest ones
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401 && localStorage.getItem("jwt_token")) {
      useAuthStore.getState().logout();
    }
    return Promise.reject(toApiError(error));
  }
);

// Every method resolves with the response body and throws on failure, so a
// failed call can never be mistaken for data.
const apiHelper = {
  get: async (url, params = {}) => (await api.get(url, { params })).data,

  post: async (url, data = {}, config = {}) =>
    (
      await api.post(url, data, {
        ...config,
        headers: { "Content-Type": "application/json", ...config.headers },
      })
    ).data,

  postFormData: async (url, formData, config = {}) =>
    (
      await api.post(url, formData, {
        ...config,
        headers: { "Content-Type": "multipart/form-data", ...config.headers },
      })
    ).data,

  put: async (url, data = {}, config = {}) =>
    (
      await api.put(url, data, {
        ...config,
        headers: { "Content-Type": "application/json", ...config.headers },
      })
    ).data,

  delete: async (url, config = {}) => (await api.delete(url, { ...config })).data,
};

export default apiHelper;
