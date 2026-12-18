/**
 * Where API requests go. On Vercel the backend shares the frontend's domain,
 * so a production build uses relative URLs unless VITE_API_URL says otherwise.
 */
export const resolveBaseUrl = (env) =>
  (env.VITE_API_URL || (env.DEV ? "http://127.0.0.1:8000" : "")).replace(
    /\/+$/,
    "",
  );
