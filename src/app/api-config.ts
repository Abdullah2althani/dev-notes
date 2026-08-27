import { HttpInterceptorFn } from "@angular/common/http";

// Backend base URL.
export const API_BASE_URL = "http://127.0.0.1:8000";

// Key under which the backend API token is kept in localStorage. The token is
// never bundled with the app, it has to be set per browser, e.g.
// localStorage.setItem("devnotes_api_token", "<token>")
export const API_TOKEN_STORAGE_KEY = "devnotes_api_token";

export const apiTokenInterceptor: HttpInterceptorFn = (request, next) => {
  const token = localStorage.getItem(API_TOKEN_STORAGE_KEY);

  if (!token || !request.url.startsWith(API_BASE_URL)) return next(request);

  return next(
    request.clone({
      setHeaders: {
        Authorization: `Bearer ${token}`,
      },
    }),
  );
};
