/**
 * ALTA Frontend Runtime Configuration (SAFE — ZERO SECRETS HERE)
 * Switch VITE_SERVER_API_URL to your deployed Render backend URL once live, e.g.:
 *   "https://alta-backend.onrender.com/api"
 */
const _isLocalHost =
  typeof window !== "undefined" &&
  (window.location.hostname === "localhost" ||
    window.location.hostname === "127.0.0.1" ||
    window.location.protocol === "file:");

window.ENV = {
  VITE_SERVER_API_URL: _isLocalHost
    ? "http://127.0.0.1:8000/api"
    : "https://alta-backend-mv6i.onrender.com/api"
};
