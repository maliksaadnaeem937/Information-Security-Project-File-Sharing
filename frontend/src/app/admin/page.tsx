"use client";

import Link from "next/link";
import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertCircle,
  ArrowRight,
  FolderLock,
  HardDrive,
  ShieldAlert,
  UserCheck,
  UserX,
  Users,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { useAuth } from "@/context/AuthContext";
import { ApiError, formatBytes, getAdminOverview, listActivityLogs } from "@/lib/api";
import type { AccessLogItem, AdminOverviewResponse } from "@/lib/types";

export default function AdminDashboardPage() {
  const { token } = useAuth();
  const [overview, setOverview] = useState<AdminOverviewResponse | null>(null);
  const [recentLogs, setRecentLogs] = useState<AccessLogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    let active = true;

    async function loadAdminData() {
      setLoading(true);
      setError(null);
      try {
        const [ov, logsRes] = await Promise.all([
          getAdminOverview(token!),
          listActivityLogs(token!, { limit: 10 }),
        ]);
        if (active) {
          setOverview(ov);
          setRecentLogs(logsRes.items);
        }
      } catch (err) {
        if (active) {
          setError(err instanceof ApiError ? err.message : "Failed to load admin overview");
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    void loadAdminData();
    return () => {
      active = false;
    };
  }, [token]);

  return (
    <AppShell
      adminOnly
      title="Admin Security Dashboard"
      subtitle="Role-based administration console for user access control, storage, and security monitoring"
    >
      {error && (
        <div className="flex items-start gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-xs text-rose-300">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {/* System Metrics */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Total Users</span>
            <Users className="h-4 w-4 text-sky-400" />
          </div>
          <p className="text-2xl font-semibold text-white mt-2">
            {loading ? "—" : overview?.total_users ?? 0}
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Active Users</span>
            <UserCheck className="h-4 w-4 text-emerald-400" />
          </div>
          <p className="text-2xl font-semibold text-emerald-300 mt-2">
            {loading ? "—" : overview?.active_users ?? 0}
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Blocked Users</span>
            <UserX className="h-4 w-4 text-rose-400" />
          </div>
          <p className="text-2xl font-semibold text-rose-300 mt-2">
            {loading ? "—" : overview?.blocked_users ?? 0}
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Encrypted Files</span>
            <FolderLock className="h-4 w-4 text-emerald-400" />
          </div>
          <p className="text-2xl font-semibold text-white mt-2">
            {loading ? "—" : overview?.total_files ?? 0}
          </p>
          <p className="text-xs text-slate-400 mt-0.5 flex items-center gap-1">
            <HardDrive className="h-3 w-3" />
            {loading ? "—" : formatBytes(overview?.total_storage_bytes ?? 0)}
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Security Alerts</span>
            <ShieldAlert className="h-4 w-4 text-amber-400" />
          </div>
          <p className="text-2xl font-semibold text-amber-300 mt-2">
            {loading ? "—" : overview?.denied_or_failed_events ?? 0}
          </p>
          <p className="text-xs text-slate-400 mt-0.5">Denied or failed events</p>
        </div>
      </div>

      {/* Quick Admin Actions */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <Link
          href="/admin/users"
          className="rounded-xl border border-slate-800 bg-slate-900/60 hover:border-emerald-500/40 p-5 flex items-center justify-between transition-colors"
        >
          <div>
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Users className="h-4 w-4 text-emerald-400" />
              Manage Users & Access
            </h2>
            <p className="text-xs text-slate-400 mt-1">
              Inspect all registered accounts, storage usage, and block or unblock users.
            </p>
          </div>
          <ArrowRight className="h-4 w-4 text-slate-400 shrink-0" />
        </Link>

        <Link
          href="/logs"
          className="rounded-xl border border-slate-800 bg-slate-900/60 hover:border-emerald-500/40 p-5 flex items-center justify-between transition-colors"
        >
          <div>
            <h2 className="text-base font-semibold text-white flex items-center gap-2">
              <Activity className="h-4 w-4 text-sky-400" />
              System-Wide Audit Logs
            </h2>
            <p className="text-xs text-slate-400 mt-1">
              Filter all uploads, downloads, ACL updates, user blocks, and denied access attempts.
            </p>
          </div>
          <ArrowRight className="h-4 w-4 text-slate-400 shrink-0" />
        </Link>
      </div>

      {/* Recent Audit Events */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 overflow-hidden">
        <div className="px-5 py-4 border-b border-slate-800 flex items-center justify-between">
          <h2 className="text-base font-semibold text-white">Recent System Security Events</h2>
          <Link href="/logs" className="text-xs text-emerald-400 hover:text-emerald-300">
            View all →
          </Link>
        </div>

        {loading ? (
          <div className="p-8 text-center text-sm text-slate-400">Loading recent events...</div>
        ) : recentLogs.length === 0 ? (
          <div className="p-8 text-center text-sm text-slate-400">No audit events recorded yet.</div>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-950/60 uppercase tracking-wider text-slate-400 border-b border-slate-800">
                <tr>
                  <th className="px-4 py-3">Timestamp</th>
                  <th className="px-4 py-3">Actor</th>
                  <th className="px-4 py-3">Action</th>
                  <th className="px-4 py-3">Status</th>
                  <th className="px-4 py-3">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/80">
                {recentLogs.map((log) => (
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
                    <td className="px-4 py-3 whitespace-nowrap">
                      <span
                        className={`inline-block rounded-full border px-2 py-0.5 text-[11px] font-medium ${
                          log.status === "success"
                            ? "bg-emerald-500/10 text-emerald-300 border-emerald-500/30"
                            : log.status === "denied"
                              ? "bg-amber-500/10 text-amber-300 border-amber-500/30"
                              : "bg-rose-500/10 text-rose-300 border-rose-500/30"
                        }`}
                      >
                        {log.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-slate-400">{log.details ?? "—"}</td>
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
