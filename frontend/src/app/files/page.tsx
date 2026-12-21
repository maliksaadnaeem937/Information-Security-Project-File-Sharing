"use client";

import React, { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { FileTable } from "@/components/FileTable";
import { FileUploadCard } from "@/components/FileUploadCard";
import { useAuth } from "@/context/AuthContext";
import { listMyFiles } from "@/lib/api";
import type { FileItem } from "@/lib/types";

export default function MyFilesPage() {
  const { token } = useAuth();
  const [files, setFiles] = useState<FileItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    let active = true;

    async function fetchFiles() {
      setLoading(true);
      setError(null);
      try {
        const res = await listMyFiles(token!);
        if (active) setFiles(res.items);
      } catch (err) {
        if (active) {
          setError(err instanceof Error ? err.message : "Failed to load files");
        }
      } finally {
        if (active) setLoading(false);
      }
    }

    void fetchFiles();
    return () => {
      active = false;
    };
  }, [token]);

  return (
    <AppShell
      title="My Files"
      subtitle="Upload, verify, decrypt, and manage your encrypted files"
    >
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

      {loading ? (
        <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-8 text-center text-sm text-slate-400">
          Loading encrypted files...
        </div>
      ) : (
        token && (
          <FileTable
            files={files}
            token={token}
            onDeleted={(deletedId) =>
              setFiles((prev) => prev.filter((item) => item.file_id !== deletedId))
            }
          />
        )
      )}
    </AppShell>
  );
}
