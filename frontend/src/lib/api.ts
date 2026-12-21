import type {
  AccessLogListResponse,
  AdminOverviewResponse,
  AdminUserItem,
  AdminUserListResponse,
  FileItem,
  FileListResponse,
  HealthResponse,
  PermissionEntry,
  PermissionFlags,
  PermissionListResponse,
  SharedFileListResponse,
  TokenResponse,
  User,
  UserSearchItem,
} from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/+$/, "") ||
  "http://127.0.0.1:8000/api";

const TOKEN_STORAGE_KEY = "sfs_access_token";

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

export function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (typeof window === "undefined") return;
  if (token) {
    window.localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    window.localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

async function parseErrorDetail(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") {
      return data.detail;
    }
    if (Array.isArray(data?.detail) && data.detail.length > 0) {
      return data.detail.map((d: { msg?: string }) => d.msg || "Validation error").join(", ");
    }
  } catch {
    // Ignore JSON parse errors on non-JSON error responses
  }
  return `Request failed with status ${res.status}`;
}

async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
  token?: string | null,
): Promise<T> {
  const headers = new Headers(options.headers);
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has("Content-Type") && options.body) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  if (!res.ok) {
    throw new ApiError(await parseErrorDetail(res), res.status);
  }

  return (await res.json()) as T;
}

export function getHealth(): Promise<HealthResponse> {
  return apiFetch<HealthResponse>("/health");
}

export function registerUser(payload: {
  username: string;
  email: string;
  password: string;
}): Promise<User> {
  return apiFetch<User>("/auth/register", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function loginUser(payload: {
  identifier: string;
  password: string;
}): Promise<TokenResponse> {
  return apiFetch<TokenResponse>("/auth/login", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getCurrentUser(token: string): Promise<User> {
  return apiFetch<User>("/auth/me", {}, token);
}

export function logoutUser(token: string): Promise<{ message: string }> {
  return apiFetch<{ message: string }>("/auth/logout", { method: "POST" }, token);
}

export function listMyFiles(token: string): Promise<FileListResponse> {
  return apiFetch<FileListResponse>("/files", {}, token);
}

export function uploadFile(token: string, file: File): Promise<FileItem> {
  const formData = new FormData();
  formData.append("file", file);
  return apiFetch<FileItem>(
    "/files/upload",
    {
      method: "POST",
      body: formData,
    },
    token,
  );
}

export async function downloadFile(
  token: string,
  fileId: string,
  fallbackFilename: string,
): Promise<{ verifiedSha256: string | null }> {
  const res = await fetch(`${API_BASE}/files/${fileId}/download`, {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  if (!res.ok) {
    throw new ApiError(await parseErrorDetail(res), res.status);
  }

  const verifiedSha256 = res.headers.get("X-File-SHA256");
  const blob = await res.blob();
  const objectUrl = window.URL.createObjectURL(blob);

  const link = document.createElement("a");
  link.href = objectUrl;
  link.download = fallbackFilename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(objectUrl);

  return { verifiedSha256 };
}

export function deleteFile(token: string, fileId: string): Promise<{ message: string }> {
  return apiFetch<{ message: string }>(
    `/files/${fileId}`,
    { method: "DELETE" },
    token,
  );
}

export function listSharedFiles(token: string): Promise<SharedFileListResponse> {
  return apiFetch<SharedFileListResponse>("/files/shared", {}, token);
}

export function replaceFileContent(
  token: string,
  fileId: string,
  file: File,
): Promise<FileItem> {
  const formData = new FormData();
  formData.append("file", file);
  return apiFetch<FileItem>(
    `/files/${fileId}/content`,
    {
      method: "PUT",
      body: formData,
    },
    token,
  );
}

export function searchUsers(token: string, query: string): Promise<UserSearchItem[]> {
  const params = new URLSearchParams({ q: query });
  return apiFetch<UserSearchItem[]>(`/users/search?${params.toString()}`, {}, token);
}

export function listFilePermissions(
  token: string,
  fileId: string,
): Promise<PermissionListResponse> {
  return apiFetch<PermissionListResponse>(`/permissions/file/${fileId}`, {}, token);
}

export function grantFilePermission(
  token: string,
  fileId: string,
  payload: PermissionFlags & { user_id?: string; identifier?: string },
): Promise<PermissionEntry> {
  return apiFetch<PermissionEntry>(
    `/permissions/file/${fileId}`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
    token,
  );
}

export function revokeFilePermission(
  token: string,
  fileId: string,
  targetUserId: string,
): Promise<{ message: string }> {
  return apiFetch<{ message: string }>(
    `/permissions/file/${fileId}/user/${targetUserId}`,
    { method: "DELETE" },
    token,
  );
}

export function listActivityLogs(
  token: string,
  filters: { action?: string; status?: string; limit?: number } = {},
): Promise<AccessLogListResponse> {
  const params = new URLSearchParams();
  if (filters.action) params.set("action", filters.action);
  if (filters.status) params.set("status", filters.status);
  if (filters.limit) params.set("limit", String(filters.limit));
  const qs = params.toString();
  return apiFetch<AccessLogListResponse>(`/logs${qs ? `?${qs}` : ""}`, {}, token);
}

export function getAdminOverview(token: string): Promise<AdminOverviewResponse> {
  return apiFetch<AdminOverviewResponse>("/admin/overview", {}, token);
}

export function listAdminUsers(
  token: string,
  filters: { q?: string; status?: string } = {},
): Promise<AdminUserListResponse> {
  const params = new URLSearchParams();
  if (filters.q) params.set("q", filters.q);
  if (filters.status) params.set("status", filters.status);
  const qs = params.toString();
  return apiFetch<AdminUserListResponse>(`/admin/users${qs ? `?${qs}` : ""}`, {}, token);
}

export function setUserBlockStatus(
  token: string,
  userId: string,
  isActive: boolean,
): Promise<AdminUserItem> {
  return apiFetch<AdminUserItem>(
    `/admin/users/${userId}/status`,
    {
      method: "PATCH",
      body: JSON.stringify({ is_active: isActive }),
    },
    token,
  );
}

export function deleteAdminUser(
  token: string,
  userId: string,
): Promise<{ message: string }> {
  return apiFetch<{ message: string }>(
    `/admin/users/${userId}`,
    { method: "DELETE" },
    token,
  );
}

export function formatBytes(bytes: number): string {
  if (bytes === 0) return "0 B";
  const units = ["B", "KB", "MB", "GB"];
  const idx = Math.min(Math.floor(Math.log(bytes) / Math.log(1024)), units.length - 1);
  const value = bytes / Math.pow(1024, idx);
  return `${value.toFixed(idx === 0 ? 0 : 1)} ${units[idx]}`;
}

export function truncateHash(hash: string, chars = 10): string {
  if (hash.length <= chars * 2 + 3) return hash;
  return `${hash.slice(0, chars)}...${hash.slice(-chars)}`;
}
