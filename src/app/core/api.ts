// Base URL of the FastAPI backend
export const API_BASE_URL = "http://127.0.0.1:8000";

// Build an absolute backend URL from a path (with or without a leading slash)
export function apiUrl(path: string): string {
  return `${API_BASE_URL}/${path.replace(/^\//, "")}`;
}
