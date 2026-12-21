"use client";

import { useSearchParams } from "next/navigation";
import React, { Suspense, useCallback, useEffect, useState } from "react";
import {
  AlertCircle,
  Check,
  KeyRound,
  Search,
  ShieldPlus,
  Trash2,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/context/AuthContext";
import {
  ApiError,
  grantFilePermission,
  listFilePermissions,
  listMyFiles,
  listSharedFiles,
  revokeFilePermission,
  searchUsers,
} from "@/lib/api";
import type { PermissionEntry, UserSearchItem } from "@/lib/types";

interface ShareableFileOption {
  file_id: string;
  filename: string;
  source: "Owned" | "Shared (Share ACL)";
}

function PermissionsManagerInner() {
  const { token } = useAuth();
  const searchParams = useSearchParams();
  const initialFileId = searchParams.get("fileId") || "";

  const [fileOptions, setFileOptions] = useState<ShareableFileOption[]>([]);
  const [selectedFileId, setSelectedFileId] = useState<string>(initialFileId);
  const [aclEntries, setAclEntries] = useState<PermissionEntry[]>([]);
  const [loadingFiles, setLoadingFiles] = useState(true);
  const [loadingAcl, setLoadingAcl] = useState(false);

  const [identifier, setIdentifier] = useState("");
  const [suggestions, setSuggestions] = useState<UserSearchItem[]>([]);
  const [canRead, setCanRead] = useState(true);
  const [canWrite, setCanWrite] = useState(false);
  const [canDelete, setCanDelete] = useState(false);
  const [canShare, setCanShare] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    let active = true;

    async function loadShareableFiles() {
      setLoadingFiles(true);
      try {
        const [ownedRes, sharedRes] = await Promise.all([
          listMyFiles(token!),
          listSharedFiles(token!),
        ]);

        const options: ShareableFileOption[] = [
          ...ownedRes.items.map((f) => ({
            file_id: f.file_id,
            filename: f.filename,
            source: "Owned" as const,
          })),
          ...sharedRes.items
            .filter((f) => f.permissions.can_share)
            .map((f) => ({
              file_id: f.file_id,
              filename: f.filename,
              source: "Shared (Share ACL)" as const,
            })),
        ];

        if (active) {
          setFileOptions(options);
          setSelectedFileId((prev) => {
            if (prev && options.some((o) => o.file_id === prev)) return prev;
            return options[0]?.file_id || "";
          });
        }
      } catch (err) {
        if (active) {
          setError(err instanceof ApiError ? err.message : "Failed to load files");
        }
      } finally {
        if (active) setLoadingFiles(false);
      }
    }

    void loadShareableFiles();
    return () => {
      active = false;
    };
  }, [token]);

  const loadPermissions = useCallback(async () => {
    if (!token || !selectedFileId) {
      setAclEntries([]);
      return;
    }
    setLoadingAcl(true);
    setError(null);
    try {
      const res = await listFilePermissions(token, selectedFileId);
      setAclEntries(res.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load permissions");
    } finally {
      setLoadingAcl(false);
    }
  }, [token, selectedFileId]);

  useEffect(() => {
    void loadPermissions();
  }, [loadPermissions]);

  useEffect(() => {
    if (!token || identifier.trim().length < 1) {
      setSuggestions([]);
      return;
    }
    let active = true;
    const timer = setTimeout(async () => {
      try {
        const users = await searchUsers(token, identifier.trim());
        if (active) setSuggestions(users);
      } catch {
        if (active) setSuggestions([]);
      }
    }, 200);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [token, identifier]);

  async function handleGrant(e: React.FormEvent) {
    e.preventDefault();
    if (!token || !selectedFileId) return;
    setError(null);
    setInfo(null);

    if (!canRead && !canWrite && !canDelete && !canShare) {
      setError("Select at least one permission (Read, Write, Delete, or Share).");
      return;
    }

    setSubmitting(true);
    try {
      const entry = await grantFilePermission(token, selectedFileId, {
        identifier: identifier.trim(),
        can_read: canRead,
        can_write: canWrite,
        can_delete: canDelete,
        can_share: canShare,
      });
      setSuggestions([]);
      setIdentifier("");
      setInfo(`Updated ACL permissions for "${entry.username}".`);
      await loadPermissions();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to grant permission");
    } finally {
      setSubmitting(false);
    }
  }

  async function handleRevoke(entry: PermissionEntry) {
    if (!token || !selectedFileId) return;
    setError(null);
    setInfo(null);
    try {
      const res = await revokeFilePermission(token, selectedFileId, entry.user_id);
      setAclEntries((prev) => prev.filter((item) => item.user_id !== entry.user_id));
      setInfo(res.message);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to revoke permission");
    }
  }

  function loadIntoEditor(entry: PermissionEntry) {
    setIdentifier(entry.username);
    setCanRead(entry.can_read);
    setCanWrite(entry.can_write);
    setCanDelete(entry.can_delete);
    setCanShare(entry.can_share);
  }

  return (
    <AppShell
      title="File Permissions (ACLs)"
      subtitle="Grant, update, and revoke Read, Write, Delete, and Share permissions per file"
    >
      {error && (
        <div className="flex items-start gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {info && (
        <div className="flex items-start gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-xs text-emerald-300">
          <Check className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{info}</span>
        </div>
      )}

      {/* File Selector */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-3">
        <label htmlFor="file-select" className="block text-sm font-medium text-white">
          Select File to Manage
        </label>
        {loadingFiles ? (
          <p className="text-xs text-slate-400">Loading your shareable files...</p>
        ) : fileOptions.length === 0 ? (
          <p className="text-xs text-slate-400">
            Upload a file first in My Files before managing ACL permissions.
          </p>
        ) : (
          <select
            id="file-select"
            value={selectedFileId}
            onChange={(e) => setSelectedFileId(e.target.value)}
            className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3.5 py-2.5 text-sm text-white focus:border-emerald-500 focus:outline-none"
          >
            {fileOptions.map((opt) => (
              <option key={opt.file_id} value={opt.file_id}>
                {opt.filename} ({opt.source})
              </option>
            ))}
          </select>
        )}
      </div>

      {/* Grant / Update ACL Form */}
      {selectedFileId && (
        <form
          onSubmit={handleGrant}
          className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4"
        >
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <ShieldPlus className="h-4 w-4 text-emerald-400" />
            Grant or Update User Permission
          </h2>

          <div className="relative space-y-1.5">
            <label htmlFor="recipient" className="block text-xs font-medium text-slate-300">
              Recipient Username or Email
            </label>
            <div className="relative">
              <Search className="h-4 w-4 text-slate-500 absolute left-3 top-3" />
              <input
                id="recipient"
                type="text"
                required
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                placeholder="Search by username or email..."
                className="w-full rounded-lg border border-slate-700 bg-slate-950 pl-9 pr-3.5 py-2.5 text-sm text-white placeholder-slate-500 focus:border-emerald-500 focus:outline-none"
              />
            </div>

            {suggestions.length > 0 && (
              <div className="rounded-lg border border-slate-700 bg-slate-950 divide-y divide-slate-800 overflow-hidden">
                {suggestions.map((u) => (
                  <button
                    key={u.user_id}
                    type="button"
                    onClick={() => {
                      setIdentifier(u.username);
                      setSuggestions([]);
                    }}
                    className="w-full px-3.5 py-2 text-left text-xs hover:bg-slate-800 flex items-center justify-between cursor-pointer"
                  >
                    <span className="font-medium text-white">{u.username}</span>
                    <span className="text-slate-400">{u.email}</span>
                  </button>
                ))}
              </div>
            )}
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {[
              { label: "Read", desc: "View & download", checked: canRead, set: setCanRead },
              { label: "Write", desc: "Replace content", checked: canWrite, set: setCanWrite },
              { label: "Delete", desc: "Delete file", checked: canDelete, set: setCanDelete },
              { label: "Share", desc: "Manage ACLs", checked: canShare, set: setCanShare },
            ].map((perm) => (
              <label
                key={perm.label}
                className={`rounded-lg border p-3 cursor-pointer transition-colors ${
                  perm.checked
                    ? "border-emerald-500/40 bg-emerald-500/10"
                    : "border-slate-800 bg-slate-950/60"
                }`}
              >
                <div className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={perm.checked}
                    onChange={(e) => perm.set(e.target.checked)}
                    className="rounded border-slate-600 accent-emerald-500"
                  />
                  <span className="text-sm font-medium text-white">{perm.label}</span>
                </div>
                <p className="text-[11px] text-slate-400 mt-1">{perm.desc}</p>
              </label>
            ))}
          </div>

          <button
            type="submit"
            disabled={submitting}
            className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 px-4 py-2 text-xs font-medium text-white cursor-pointer"
          >
            <KeyRound className="h-3.5 w-3.5" />
            {submitting ? "Saving ACL..." : "Grant / Update Permission"}
          </button>
        </form>
      )}

      {/* Current ACL Table */}
      {selectedFileId && (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
          <div className="px-5 py-4 border-b border-slate-800">
            <h2 className="text-base font-semibold text-white">
              Active Access Control List ({aclEntries.length})
            </h2>
          </div>

          {loadingAcl ? (
            <div className="p-8 text-center text-sm text-slate-400">
              Loading access control list...
            </div>
          ) : aclEntries.length === 0 ? (
            <div className="p-8 text-center text-sm text-slate-400">
              Only the owner currently has access to this file.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400 border-b border-slate-800">
                  <tr>
                    <th className="px-5 py-3">User</th>
                    <th className="px-4 py-3">Permissions</th>
                    <th className="px-4 py-3">Granted At</th>
                    <th className="px-5 py-3 text-right">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/80">
                  {aclEntries.map((entry) => {
                    const flags = [
                      entry.can_read ? "Read" : null,
                      entry.can_write ? "Write" : null,
                      entry.can_delete ? "Delete" : null,
                      entry.can_share ? "Share" : null,
                    ].filter(Boolean) as string[];

                    return (
                      <tr key={entry.permission_id} className="hover:bg-slate-800/30">
                        <td className="px-5 py-3.5">
                          <p className="font-medium text-white">{entry.username}</p>
                          <p className="text-xs text-slate-400">{entry.email}</p>
                        </td>
                        <td className="px-4 py-3.5">
                          <div className="flex flex-wrap gap-1">
                            {flags.map((flag) => (
                              <span
                                key={flag}
                                className="rounded-full bg-emerald-500/10 border border-emerald-500/30 px-2.5 py-0.5 text-xs font-medium text-emerald-300"
                              >
                                {flag}
                              </span>
                            ))}
                          </div>
                        </td>
                        <td className="px-4 py-3.5 text-xs text-slate-400 whitespace-nowrap">
                          {new Date(entry.granted_at).toLocaleString()}
                        </td>
                        <td className="px-5 py-3.5 text-right whitespace-nowrap">
                          <div className="inline-flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => loadIntoEditor(entry)}
                              className="px-2.5 py-1.5 rounded-lg text-xs font-medium bg-slate-800 text-slate-200 border border-slate-700 hover:bg-slate-700 cursor-pointer"
                            >
                              Edit
                            </button>
                            <button
                              type="button"
                              onClick={() => handleRevoke(entry)}
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium bg-slate-800 text-slate-300 border border-slate-700 hover:bg-rose-500/15 hover:text-rose-300 hover:border-rose-500/30 cursor-pointer"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                              Revoke
                            </button>
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </AppShell>
  );
}

export default function PermissionsPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-screen flex items-center justify-center bg-slate-950 text-slate-300 text-sm">
          Loading permissions manager...
        </div>
      }
    >
      <PermissionsManagerInner />
    </Suspense>
  );
}
