"use client";

import React, { useRef, useState } from "react";
import { AlertCircle, CheckCircle2, Lock, UploadCloud } from "lucide-react";
import { ApiError, formatBytes, uploadFile } from "@/lib/api";
import type { FileItem } from "@/lib/types";

const ALLOWED_EXTENSIONS = [
  ".pdf",
  ".txt",
  ".csv",
  ".json",
  ".md",
  ".png",
  ".jpg",
  ".jpeg",
  ".docx",
  ".xlsx",
  ".zip",
];

export function FileUploadCard({
  token,
  onUploaded,
}: {
  token: string;
  onUploaded: (file: FileItem) => void;
}) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  async function processFile(selectedFile: File) {
    setError(null);
    setSuccess(null);

    if (selectedFile.size > 25 * 1024 * 1024) {
      setError("File exceeds the 25 MB upload limit.");
      return;
    }

    setIsUploading(true);
    try {
      const created = await uploadFile(token, selectedFile);
      onUploaded(created);
      setSuccess(
        `Encrypted & stored "${created.filename}" (${formatBytes(created.file_size)}) with SHA-256 verification.`,
      );
    } catch (err) {
      if (err instanceof ApiError) {
        setError(err.message);
      } else {
        setError("Failed to upload file. Verify the backend server is running.");
      }
    } finally {
      setIsUploading(false);
      if (inputRef.current) {
        inputRef.current.value = "";
      }
    }
  }

  function handleFileChange(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file) {
      void processFile(file);
    }
  }

  function handleDrop(e: React.DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) {
      void processFile(file);
    }
  }

  return (
    <div className="rounded-xl border border-slate-800 bg-slate-900/60 p-5 space-y-4">
      <div className="flex items-center justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <Lock className="h-4 w-4 text-emerald-400" />
            Upload & Encrypt File
          </h2>
          <p className="text-xs text-slate-400 mt-0.5">
            Files are hashed with SHA-256 and encrypted with per-file AES-256-GCM keys before storage.
          </p>
        </div>
        <span className="text-xs text-slate-400 shrink-0">Max 25 MB</span>
      </div>

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setIsDragging(true);
        }}
        onDragLeave={() => setIsDragging(false)}
        onDrop={handleDrop}
        onClick={() => !isUploading && inputRef.current?.click()}
        className={`rounded-xl border-2 border-dashed p-6 text-center transition-colors cursor-pointer ${
          isDragging
            ? "border-emerald-400 bg-emerald-500/10"
            : "border-slate-700 hover:border-slate-500 bg-slate-950/50"
        }`}
      >
        <input
          ref={inputRef}
          type="file"
          accept={ALLOWED_EXTENSIONS.join(",")}
          onChange={handleFileChange}
          className="hidden"
        />
        <UploadCloud className="h-8 w-8 text-emerald-400 mx-auto mb-2" />
        <p className="text-sm font-medium text-slate-200">
          {isUploading ? "Encrypting & uploading..." : "Drop a file here, or click to browse"}
        </p>
        <p className="text-xs text-slate-400 mt-1">
          Allowed: {ALLOWED_EXTENSIONS.join(" ")}
        </p>
      </div>

      {error && (
        <div className="flex items-start gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
          <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}

      {success && (
        <div className="flex items-start gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-300">
          <CheckCircle2 className="h-4 w-4 shrink-0 mt-0.5" />
          <span>{success}</span>
        </div>
      )}
    </div>
  );
}
