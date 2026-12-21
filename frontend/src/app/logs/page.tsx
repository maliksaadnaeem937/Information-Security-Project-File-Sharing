"use client";

import React, { useCallback, useEffect, useState } from "react";
import { Activity, AlertCircle, RefreshCw } from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/context/AuthContext";
import { ApiError, listActivityLogs } from "@/lib/api";
import type { AccessLogItem } from "@/lib/types";

const ACTION_OPTIONS = [
  "",
  "file_uploaded",
  "file_downloaded",
  "file_updated",
  "file_shared",
  "permission_granted",
  "permission_revoked",
  "file_deleted",
  "unauthorized_access",
  "integrity_failure",
  "user_blocked",
  "user_unblocked",
  "user_deleted",
];

function statusStyle(status: string): string {
  switch (status) {
    case "success":
      return "bg-emerald-500/10 text-emerald-300 border-emerald-500/30";
    case "denied":
      return "bg-amber-500/10 text-amber-300 border-amber-500/30";
    case "failed":
      return "bg-rose-500/10 text-rose-300 border-rose-500/30";
    default:
      return "bg-slate-800 text-slate-300 border-slate-700";
  }
}

export default function ActivityLogsPage() {
  const { token, user } = useAuth();
  const [logs, setLogs] = useState<AccessLogItem[]>([]);
  const [actionFilter, setActionFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchLogs = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError(null);
    try {
      const res = await listActivityLogs(token, {
        action: actionFilter || undefined,
        status: statusFilter || undefined,
        limit: 100,
      });
      setLogs(res.items);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to load activity logs");
    } finally {
      setLoading(false);
    }
  }, [token, actionFilter, statusFilter]);

  useEffect(() => {
    void fetchLogs();
  }, [fetchLogs]);

  return (
    <AppShell
      title="Activity Logs"
      subtitle={
        user?.role === "admin"
          ? "System-wide security audit trail (Admin View)"
          : "Audit trail for your activity and files you own"
      }
    >
      {/* Filters */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4 flex flex-wrap items-center gap-3 justify-between">
        <div className="flex flex-wrap items-center gap-3">
          <select
            value={actionFilter}
            onChange={(e) => setActionFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
          >
            <option value="">All Actions</option>
            {ACTION_OPTIONS.filter(Boolean).map((act) => (
              <option key={act} value={act}>
                {act}
              </option>
            ))}
          </select>

          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white focus:border-emerald-500 focus:outline-none"
          >
            <option value="">All Statuses</option>
            <option value="success">success</option>
            <option value="denied">denied</option>
            <option value="failed">failed</option>
          </select>
        </div>

        <button
          type="button"
          onClick={() => void fetchLogs()}
          className="inline-flex items-center gap-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 border border-slate-700 px-3 py-2 text-xs font-medium text-slate-200 cursor-pointer"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Refresh
        </button>
      </div>

      {error && (
        <div className="flex items-start gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800 flex items-center gap-2">
          <Activity className="h-4 w-4 text-emerald-400" />
          <h2 className="text-base font-semibold text-white">
            Audit Events ({logs.length})
          </h2>
        </div>

        {loading ? (
          <div className="p-10 text-center text-sm text-slate-400">
            Loading audit logs...
          </div>
        ) : logs.length === 0 ? (
          <div className="p-10 text-center text-sm text-slate-400">
            No matching audit log events found.
          </div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-950/60 uppercase tracking-wider text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="px-4 py-3">Timestamp</th>
                  <th className="px-4 py-3">User</th>
                  <th className="px-4 py-3">Action</th>
                  <th className="px-4 py-3">File</th>
                  <th className="px-4 py-3">IP Address</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {logs.map((log) => (
                  <tr key={log.log_id} className="hover:bg-slate-800/30">
                    <td className="px-4 py-3 text-slate-400 whitespace-nowrap">
                      {new Date(log.timestamp).toLocaleString()}
                    </td>
                    <td className="px-4 py-3 font-medium text-white whitespace-nowrap">
                      {log.username ?? "system"}
                    </td>
                    <td className="px-4 py-3 font-mono text-sky-300 whitespace-nowrap">
                      {log.action}
                    </td>
                    <td className="px-4 py-3 text-slate-300 whitespace-nowrap">
                      {log.filename ?? "—"}
                    </td>
                    <td className="px-4 py-3 font-mono text-slate-400 whitespace-nowrap">
                      {log.ip_address ?? "—"}
                    </td>
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span
                        className={`inline-block rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${statusStyle(
                          log.status,
                        )}`}
                      >
                        {log.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-400 max-w-xs truncate" title={log.details || ""}>
                      {log.details ?? "—"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </AppShell>
  );
}
