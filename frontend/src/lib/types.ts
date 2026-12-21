export interface User {
  user_id: string;
  username: string;
  email: string;
  role: string;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in_minutes: number;
  user: User;
}

export interface FileItem {
  file_id: string;
  owner_id: string;
  filename: string;
  content_type: string;
  encrypted: boolean;
  sha256_hash: string;
  file_size: number;
  uploaded_at: string;
}

export interface FileListResponse {
  items: FileItem[];
  total: number;
}

export interface HealthResponse {
  status: string;
  database: string;
}

export interface PermissionFlags {
  can_read: boolean;
  can_write: boolean;
  can_delete: boolean;
  can_share: boolean;
}

export interface SharedFileItem extends FileItem {
  owner_username: string;
  permissions: PermissionFlags;
}

export interface SharedFileListResponse {
  items: SharedFileItem[];
  total: number;
}

export interface UserSearchItem {
  user_id: string;
  username: string;
  email: string;
}

export interface PermissionEntry {
  permission_id: string;
  file_id: string;
  user_id: string;
  username: string;
  email: string;
  can_read: boolean;
  can_write: boolean;
  can_delete: boolean;
  can_share: boolean;
  granted_at: string;
}

export interface PermissionListResponse {
  file_id: string;
  filename: string;
  items: PermissionEntry[];
  total: number;
}

export interface AccessLogItem {
  log_id: string;
  user_id: string | null;
  username: string | null;
  file_id: string | null;
  filename: string | null;
  action: string;
  ip_address: string | null;
  timestamp: string;
  status: string;
  details: string | null;
}

export interface AccessLogListResponse {
  items: AccessLogItem[];
  total: number;
}

export interface AdminUserItem {
  user_id: string;
  username: string;
  email: string;
  role: string;
  is_active: boolean;
  created_at: string;
  file_count: number;
  total_storage_bytes: number;
}

export interface AdminUserListResponse {
  items: AdminUserItem[];
  total: number;
}

export interface AdminOverviewResponse {
  total_users: number;
  active_users: number;
  blocked_users: number;
  total_files: number;
  total_storage_bytes: number;
  denied_or_failed_events: number;
}
