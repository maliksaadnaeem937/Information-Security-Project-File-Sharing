"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";
import { ShieldCheck } from "lucide-react";
import { useAuth } from "@/context/AuthContext";

export default function HomePage() {
  const { user, isLoading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!isLoading) {
      if (!user) {
        router.replace("/login");
      } else {
        router.replace(user.role === "admin" ? "/admin" : "/dashboard");
      }
    }
  }, [isLoading, user, router]);

  return (
    <div className="min-h-screen flex items-center justify-center bg-slate-950 text-slate-300">
      <div className="flex items-center gap-3 text-sm">
        <ShieldCheck className="h-5 w-5 animate-pulse text-emerald-400" />
        <span>Loading SecureVault...</span>
      </div>
    </div>
  );
}
