"use client";

import Link from "next/link";
import React, { useState } from "react";
import {
  AlertCircle,
  Check,
  Copy,
  Download,
  FileText,
  Lock,
  Share2,
  Trash2,
} from "lucide-react";
import {
  ApiError,
  deleteFile,
  downloadFile,
  formatBytes,
  truncateHash,
} from "@/lib/api";
import type { FileItem } from "@/lib/types";

export function FileTable({
  files,
  token,
  onDeleted,
}: {
  files: FileItem[];
  token: string;
  onDeleted: (fileId: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [order, setOrder] = useState("recent");
  const visible = files.filter(item =>
    item.filename.toLowerCase().includes(query.trim().toLowerCase())
  ).sort((a,b) => {
    if (order === "name") return a.filename.localeCompare(b.filename);
    if (order === "size") return b.file_size - a.file_size;
    return Date.parse(b.uploaded_at) - Date.parse(a.uploaded_at);
  });
  const [busyId, setBusyId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [statusError, setStatusError] = useState<string | null>(null);
  const [statusInfo, setStatusInfo] = useState<string | null>(null);

  async function handleDownload(item: FileItem) {
    setStatusError(null);
    setStatusInfo(null);
    setBusyId(item.file_id);
    try {
      const { verifiedSha256 } = await downloadFile(token, item.file_id, item.filename);
      setStatusInfo(
        `Decrypted "${item.filename}" and verified SHA-256 integrity${
          verifiedSha256 ? ` (${truncateHash(verifiedSha256, 8)})` : ""
        }.`,
      );
    } catch (err) {
      if (err instanceof ApiError) {
        setStatusError(err.message);
      } else {
        setStatusError("Download failed.");
      }
    } finally {
      setBusyId(null);
    }
  }

  async function handleDelete(item: FileItem) {
    setStatusError(null);
    setStatusInfo(null);
    setBusyId(item.file_id);
    try {
      await deleteFile(token, item.file_id);
      onDeleted(item.file_id);
      setConfirmDeleteId(null);
      setStatusInfo(`Deleted "${item.filename}" from encrypted storage.`);
    } catch (err) {
      if (err instanceof ApiError) {
        setStatusError(err.message);
      } else {
        setStatusError("Delete failed.");
      }
    } finally {
      setBusyId(null);
    }
  }

  async function handleCopyHash(item: FileItem) {
    try {
      await navigator.clipboard.writeText(item.sha256_hash);
      setCopiedId(item.file_id);
      setTimeout(() => setCopiedId((prev) => (prev === item.file_id ? null : prev)), 1500);
    } catch {
      // Ignore clipboard failures in restricted contexts
    }
  }

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
      <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
        <h2 className="text-base font-semibold text-white">
          Encrypted files ({visible.length} of {files.length})
        </h2>
      </div>

      <div className="flex flex-wrap gap-3 px-5 py-4">
        <input className="flex-1 min-w-0 rounded-lg border border-slate-700 bg-slate-950 text-white px-4 py-2"
          type="search" placeholder="Search by filename" aria-label="Search by filename"
          value={query} onChange={e => { setQuery(e.target.value); setConfirmDeleteId(null); }} />
        <select aria-label="Sort files" value={order} onChange={e => setOrder(e.target.value)}
          className="rounded-lg border border-slate-700 bg-slate-950 text-white px-4 py-2">
          <option value="recent">Newest first</option>
          <option value="name">Filename A–Z</option>
          <option value="size">Largest first</option>
        </select>
      </div>
      {statusError && (
        <div className="mx-5 mt-4 flex items-start gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{statusError}</span>
        </div>
      )}

      {statusInfo && (
        <div className="mx-5 mt-4 flex items-start gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300">
          <Check className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{statusInfo}</span>
        </div>
      )}

      {files.length > 0 && !visible.length ? (
        <p className="p-6 text-slate-300" role="status">No files match this name. <button type="button"
          className="underline" onClick={() => setQuery("")}>Clear search</button></p>
      ) : files.length === 0 ? (
        <div className="p-10 text-center text-sm text-slate-400">
          No encrypted files uploaded yet. Upload your first file above.
        </div>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="bg-slate-950/60 text-xs uppercase tracking-wider text-slate-400 border-b border-slate-800">
              <tr>
                <th className="px-5 py-3">Filename</th>
                <th className="px-4 py-3">Size</th>
                <th className="px-4 py-3">Security</th>
                <th className="px-4 py-3">SHA-256 Digest</th>
                <th className="px-4 py-3">Uploaded</th>
                <th className="px-5 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-800/80">
              {visible.map((item) => {
                const isBusy = busyId === item.file_id;
                const confirming = confirmDeleteId === item.file_id;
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
                    <td className="px-4 py-3.5 text-slate-300 whitespace-nowrap">
                      {formatBytes(item.file_size)}
                    </td>
                    <td className="px-4 py-3.5 whitespace-nowrap">
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/10 border border-emerald-500/30 px-2.5 py-0.5 text-xs font-medium text-emerald-300">
                        <Lock className="h-3 w-3" />
                        AES-256-GCM
                      </span>
                    </td>
                    <td className="px-4 py-3.5">
                      <button
                        type="button"
                        onClick={() => handleCopyHash(item)}
                        title={item.sha256_hash}
                        className="inline-flex items-center gap-1.5 font-mono text-xs text-slate-300 hover:text-white bg-slate-950 px-2 py-1 rounded border border-slate-800 cursor-pointer"
                      >
                        <span>{truncateHash(item.sha256_hash, 7)}</span>
                        {copiedId === item.file_id ? (
                          <Check className="h-3 w-3 text-emerald-400" />
                        ) : (
                          <Copy className="h-3 w-3 text-slate-400" />
                        )}
                      </button>
                    </td>
                    <td className="px-4 py-3.5 text-xs text-slate-400 whitespace-nowrap">
                      {new Date(item.uploaded_at).toLocaleString()}
                    </td>
                    <td className="px-5 py-3.5 text-right whitespace-nowrap">
                      <div className="inline-flex items-center gap-2">
                        <Link
                          href={`/permissions?fileId=${item.file_id}`}
                          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium bg-slate-800 text-slate-200 border border-slate-700 hover:bg-slate-700"
                        >
                          <Share2 className="h-3.5 w-3.5" />
                          Share
                        </Link>
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => handleDownload(item)}
                          className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 hover:bg-emerald-500/25 disabled:opacity-50 cursor-pointer"
                        >
                          <Download className="h-3.5 w-3.5" />
                          Download
                        </button>

                        {confirming ? (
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
                        )}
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
  );
}
