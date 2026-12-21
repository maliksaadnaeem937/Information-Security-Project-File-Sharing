"use client";

import Link from "next/link";
import React, { useEffect, useState } from "react";
import {
  CheckCircle2,
  Database,
  FileCheck2,
  FolderLock,
  HardDrive,
  Lock,
  ShieldCheck,
} from "lucide-react";
import { AppShell } from "@/components/AppShell";
import { FileTable } from "@/components/FileTable";
import { FileUploadCard } from "@/components/FileUploadCard";
import { useAuth } from "@/context/AuthContext";
import { formatBytes, getHealth, listMyFiles } from "@/lib/api";
import type { FileItem, HealthResponse } from "@/lib/types";

export default function DashboardPage() {
  const { token, user } = useAuth();
  const [files, setFiles] = useState<FileItem[]>([]);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    let active = true;

    async function loadDashboard() {
      setLoading(true);
      setError(null);
      try {
        const [filesRes, healthRes] = await Promise.all([
          listMyFiles(token!),
          getHealth().catch(() => null),
        ]);
        if (active) {
          setFiles(filesRes.items);
          setHealth(healthRes);
        }
      } catch (err) {
        if (active) {
          setError(err instanceof Error ? err.message : "Failed to load dashboard data");
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    void loadDashboard();
    return () => {
      active = false;
    };
  }, [token]);

  const totalSize = files.reduce((sum, item) => sum + item.file_size, 0);

  return (
    <AppShell
      title={`Welcome back, ${user?.username ?? ""}`}
      subtitle="Encrypted file vault overview and active security controls"
    >
      {/* Top Stats */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Encrypted Files</span>
            <FolderLock className="h-4 w-4 text-emerald-400" />
          </div>
          <p className="text-2xl font-semibold text-white mt-2">
            {loading ? "—" : files.length}
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Protected Storage</span>
            <HardDrive className="h-4 w-4 text-sky-400" />
          </div>
          <p className="text-2xl font-semibold text-white mt-2">
            {loading ? "—" : formatBytes(totalSize)}
          </p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Cipher & Integrity</span>
            <Lock className="h-4 w-4 text-emerald-400" />
          </div>
          <p className="text-sm font-semibold text-white mt-2">AES-256-GCM</p>
          <p className="text-xs text-slate-400 mt-0.5">SHA-256 verified downloads</p>
        </div>

        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>Backend API & DB</span>
            <Database className="h-4 w-4 text-emerald-400" />
          </div>
          <div className="flex items-center gap-2 mt-2">
            <CheckCircle2
              className={`h-4 w-4 ${health?.status === "ok" ? "text-emerald-400" : "text-amber-400"}`}
            />
            <span className="text-sm font-semibold text-white">
              {health?.status === "ok" ? "Connected" : "Checking..."}
            </span>
          </div>
          <p className="text-xs text-slate-400 mt-0.5">
            FastAPI • {health?.database ?? "SQLite/PostgreSQL"}
          </p>
        </div>
      </div>

      {/* Active Security Guarantees */}
      <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5">
        <h2 className="text-sm font-semibold text-white flex items-center gap-2 mb-3">
          <ShieldCheck className="h-4 w-4 text-emerald-400" />
          Active Security Controls (Phase 1)
        </h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
            <p className="font-medium text-emerald-300">Argon2id + JWT Auth</p>
            <p className="text-slate-400 mt-1">
              Passwords hashed with Argon2id; endpoints protected via Bearer JWT and role guards.
            </p>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3">
            <p className="font-medium text-emerald-300">Wrapped Per-File DEKs</p>
            <p className="text-slate-400 mt-1">
              Each file uses a unique 256-bit AES-GCM key wrapped by the server master key.
            </p>
          </div>
          <div className="rounded-lg border border-slate-800 bg-slate-950/60 p-3 flex flex-col justify-between">
            <div>
              <p className="font-medium text-emerald-300 flex items-center gap-1.5">
                <FileCheck2 className="h-3.5 w-3.5" />
                SHA-256 Verification
              </p>
              <p className="text-slate-400 mt-1">
                Plaintext digest is verified after decryption on every download.
              </p>
            </div>
          </div>
        </div>
      </div>

      {token && (
        <FileUploadCard
          token={token}
          onUploaded={(newFile) => setFiles((prev) => [newFile, ...prev])}
        />
      )}

      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-300">
          {error}
        </div>
      )}

      {token && !loading && (
        <div className="space-y-2">
          <FileTable
            files={files.slice(0, 5)}
            token={token}
            onDeleted={(deletedId) =>
              setFiles((prev) => prev.filter((item) => item.file_id !== deletedId))
            }
          />
          {files.length > 5 && (
            <div className="text-right">
              <Link
                href="/files"
                className="text-xs font-medium text-emerald-400 hover:text-emerald-300"
              >
                View all {files.length} files →
              </Link>
            </div>
          )}
        </div>
      )}
    </AppShell>
  );
}
