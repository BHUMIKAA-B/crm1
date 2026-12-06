import axios from "axios";

const BACKEND_URL =
  process.env.REACT_APP_BACKEND_URL ||
  (typeof window !== "undefined" && window.location.origin.startsWith("http")
    ? window.location.origin
    : "");

export const PCC_API_BASE = `${BACKEND_URL}/api/pcc`;
export const PCC_TOKEN_KEY = "pcc_access_token";
export const PCC_USER_KEY = "pcc_owner_user";

const pccApi = axios.create({ baseURL: PCC_API_BASE });

pccApi.interceptors.request.use((config) => {
  const token = localStorage.getItem(PCC_TOKEN_KEY);
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
});

pccApi.interceptors.response.use(
  (r) => r,
  (error) => {
    if (error?.response?.status === 401) {
      localStorage.removeItem(PCC_TOKEN_KEY);
      localStorage.removeItem(PCC_USER_KEY);
      if (
        typeof window !== "undefined" &&
        window.location.pathname.startsWith("/personal-command-centre") &&
        !window.location.pathname.endsWith("/login")
      ) {
        window.location.replace("/personal-command-centre/login");
      }
    }
    return Promise.reject(error);
  }
);

export default pccApi;
