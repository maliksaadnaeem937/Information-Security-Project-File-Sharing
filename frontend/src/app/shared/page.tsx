"use client";

import Link from "next/link";
import React, { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  Check,
  Copy,
  Download,
  FileText,
  KeyRound,
  RefreshCw,
  Trash2,
  User as UserIcon,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/context/AuthContext";
import {
  ApiError,
  deleteFile,
  downloadFile,
  formatBytes,
  listSharedFiles,
  replaceFileContent,
  truncateHash,
} from "@/lib/api";
import type { SharedFileItem } from "@/lib/types";

export default function SharedFilesPage() {
  const { token } = useAuth();
  const [files, setFiles] = useState<SharedFileItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);

  const replaceInputRef = useRef<HTMLInputElement | null>(null);
  const [replaceTargetId, setReplaceTargetId] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    let active = true;

    async function load() {
      setLoading(true);
      setError(null);
      try {
        const res = await listSharedFiles(token!);
        if (active) setFiles(res.items);
      } catch (err) {
        if (active) {
          setError(err instanceof ApiError ? err.message : "Failed to load shared files");
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    void load();
    return () => {
      active = false;
    };
  }, [token]);

  async function handleDownload(item: SharedFileItem) {
    if (!token) return;
    setError(null);
    setInfo(null);
    setBusyId(item.file_id);
    try {
      const { verifiedSha256 } = await downloadFile(token, item.file_id, item.filename);
      setInfo(
        `Decrypted "${item.filename}" and verified SHA-256 integrity${
          verifiedSha256 ? ` (${truncateHash(verifiedSha256, 8)})` : ""
        }.`,
      );
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Download failed");
    } finally {
      setBusyId(null);
    }
  }

  function triggerReplace(fileId: string) {
    setReplaceTargetId(fileId);
    replaceInputRef.current?.click();
  }

  async function handleReplaceSelected(e: React.ChangeEvent<HTMLInputElement>) {
    const selected = e.target.files?.[0];
    const targetId = replaceTargetId;
    if (!selected || !targetId || !token) return;

    setError(null);
    setInfo(null);
    setBusyId(targetId);
    try {
      const updated = await replaceFileContent(token, targetId, selected);
      setFiles((prev) =>
        prev.map((item) =>
          item.file_id === targetId
            ? {
                ...item,
                filename: updated.filename,
                content_type: updated.content_type,
                sha256_hash: updated.sha256_hash,
                file_size: updated.file_size,
                uploaded_at: updated.uploaded_at,
              }
            : item,
        ),
      );
      setInfo(`Re-encrypted and updated "${updated.filename}" (${formatBytes(updated.file_size)}).`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to replace file content");
    } finally {
      setBusyId(null);
      setReplaceTargetId(null);
      if (replaceInputRef.current) replaceInputRef.current.value = "";
    }
  }

  async function handleDelete(item: SharedFileItem) {
    if (!token) return;
    setError(null);
    setInfo(null);
    setBusyId(item.file_id);
    try {
      await deleteFile(token, item.file_id);
      setFiles((prev) => prev.filter((f) => f.file_id !== item.file_id));
      setConfirmDeleteId(null);
      setInfo(`Deleted shared file "${item.filename}".`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Delete failed");
    } finally {
      setBusyId(null);
    }
  }

  async function handleCopyHash(item: SharedFileItem) {
    try {
      await navigator.clipboard.writeText(item.sha256_hash);
      setCopiedId(item.file_id);
      setTimeout(() => setCopiedId((prev) => (prev === item.file_id ? null : prev)), 1500);
    } catch {
      // Ignore clipboard failures
    }
  }

  return (
    <AppShell
      title="Shared Files"
      subtitle="Encrypted files shared with your account via Access Control Lists (ACLs)"
    >
      <input
        ref={replaceInputRef}
        type="file"
        onChange={handleReplaceSelected}
        className="hidden"
      />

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

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
          <h2 className="text-base font-semibold text-white">
            Shared With Me ({files.length})
          </h2>
        </div>

        {loading ? (
          <div className="p-10 text-center text-sm text-slate-400">
            Loading shared files...
          </div>
        ) : files.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-400">
            No files have been shared with you yet.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead className="bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="px-5 py-3">Filename</th>
                  <th className="px-4 py-3">Owner</th>
                  <th className="px-4 py-3">Permissions</th>
                  <th className="px-4 py-3">Size</th>
                  <th className="px-4 py-3">SHA-256</th>
                  <th className="px-5 py-3 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {files.map((item) => {
                  const isBusy = busyId === item.file_id;
                  const confirming = confirmDeleteId === item.file_id;
                  const perms = item.permissions;
                  const permBadges = [
                    perms.can_read ? "Read" : null,
                    perms.can_write ? "Write" : null,
                    perms.can_delete ? "Delete" : null,
                    perms.can_share ? "Share" : null,
                  ].filter(Boolean) as string[];

                  return (
                    <tr key={item.file_id} className="hover:bg-slate-800/30">
                      <td className="px-5 py-3.5">
                        <div className="flex items-center gap-2.5">
                          <FileText className="h-4 w-4 text-slate-400 shrink-0" />
                          <div>
                            <p className="font-medium text-white">{item.filename}</p>
                            <p className="text-xs text-slate-500">{item.content_type}</p>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3.5 whitespace-nowrap">
                        <span className="inline-flex items-center gap-1.5 text-xs text-slate-300">
                          <UserIcon className="h-3.5 w-3.5 text-slate-400" />
                          {item.owner_username}
                        </span>
                      </td>
                      <td className="px-4 py-3.5">
                        <div className="flex flex-wrap gap-1">
                          {permBadges.map((label) => (
                            <span
                              key={label}
                              className="rounded-full bg-sky-500/10 border border-sky-500/30 px-2 py-0.5 text-[11px] font-medium text-sky-300"
                            >
                              {label}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td className="px-4 py-3.5 text-slate-300 whitespace-nowrap">
                        {formatBytes(item.file_size)}
                      </td>
                      <td className="px-4 py-3.5">
                        <button
                          type="button"
                          onClick={() => handleCopyHash(item)}
                          title={item.sha256_hash}
                          className="inline-flex items-center gap-1.5 font-mono text-xs text-slate-300 hover:text-white bg-slate-950 px-2 py-1 rounded border border-slate-800 cursor-pointer"
                        >
                          <span>{truncateHash(item.sha256_hash, 6)}</span>
                          {copiedId === item.file_id ? (
                            <Check className="h-3 w-3 text-emerald-400" />
                          ) : (
                            <Copy className="h-3 w-3 text-slate-400" />
                          )}
                        </button>
                      </td>
                      <td className="px-5 py-3.5 text-right whitespace-nowrap">
                        <div className="inline-flex items-center gap-2">
                          {perms.can_read && (
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() => handleDownload(item)}
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 hover:bg-emerald-500/25 disabled:opacity-50 cursor-pointer"
                            >
                              <Download className="h-3.5 w-3.5" />
                              Download
                            </button>
                          )}

                          {perms.can_write && (
                            <button
                              type="button"
                              disabled={isBusy}
                              onClick={() => triggerReplace(item.file_id)}
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium bg-sky-500/15 text-sky-300 border border-sky-500/30 hover:bg-sky-500/25 disabled:opacity-50 cursor-pointer"
                            >
                              <RefreshCw className="h-3.5 w-3.5" />
                              Replace
                            </button>
                          )}

                          {perms.can_share && (
                            <Link
                              href={`/permissions?fileId=${item.file_id}`}
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium bg-slate-800 text-slate-200 border border-slate-700 hover:bg-slate-700"
                            >
                              <KeyRound className="h-3.5 w-3.5" />
                              ACLs
                            </Link>
                          )}

                          {perms.can_delete &&
                            (confirming ? (
                              <div className="inline-flex items-center gap-1">
                                <button
                                  type="button"
                                  disabled={isBusy}
                                  onClick={() => handleDelete(item)}
                                  className="px-2.5 py-1.5 rounded-lg text-xs font-medium bg-rose-600 text-white hover:bg-rose-500 disabled:opacity-50 cursor-pointer"
                                >
                                  Confirm
                                </button>
                                <button
                                  type="button"
                                  disabled={isBusy}
                                  onClick={() => setConfirmDeleteId(null)}
                                  className="px-2 py-1.5 rounded-lg text-xs font-medium bg-slate-800 text-slate-300 hover:text-white cursor-pointer"
                                >
                                  Cancel
                                </button>
                              </div>
                            ) : (
                              <button
                                type="button"
                                disabled={isBusy}
                                onClick={() => setConfirmDeleteId(item.file_id)}
                                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg text-xs font-medium bg-slate-800 text-slate-300 border border-slate-700 hover:bg-rose-500/15 hover:text-rose-300 hover:border-rose-500/30 disabled:opacity-50 cursor-pointer"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                                Delete
                              </button>
                            ))}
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
    </AppShell>
  );
}
