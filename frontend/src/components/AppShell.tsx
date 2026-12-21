"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import React, { useEffect } from "react";
import {
  Activity,
  FolderLock,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Share2,
  ShieldAlert,
  ShieldCheck,
  Users,
} from "lucide-react";
import { useAuth } from "@/context/AuthContext";

interface NavItem {
  href: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  badge?: string;
}

const USER_NAV_ITEMS: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { href: "/files", label: "My Files", icon: FolderLock },
  { href: "/shared", label: "Shared Files", icon: Share2 },
  { href: "/permissions", label: "Permissions", icon: KeyRound },
  { href: "/logs", label: "Activity Logs", icon: Activity },
];

const ADMIN_NAV_ITEMS: NavItem[] = [
  { href: "/admin", label: "Admin Dashboard", icon: ShieldAlert },
  { href: "/admin/users", label: "Manage Users", icon: Users },
  { href: "/logs", label: "System Audit Logs", icon: Activity },
  { href: "/files", label: "My Files", icon: FolderLock },
];

export function AppShell({
  title,
  subtitle,
  adminOnly = false,
  children,
}: {
  title: string;
  subtitle?: string;
  adminOnly?: boolean;
  children: React.ReactNode;
}) {
  const { user, isLoading, logout } = useAuth();
  const router = useRouter();
  const pathname = usePathname();

  useEffect(() => {
    if (!isLoading && !user) {
      router.replace("/login");
    } else if (!isLoading && user && adminOnly && user.role !== "admin") {
      router.replace("/dashboard");
    }
  }, [isLoading, user, adminOnly, router]);

  if (isLoading || !user) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-950 text-slate-300">
        <div className="flex items-center gap-3 text-sm">
          <ShieldCheck className="h-5 w-5 animate-pulse text-emerald-400" />
          <span>Verifying encrypted session...</span>
        </div>
      </div>
    );
  }

  if (adminOnly && user.role !== "admin") {
    return (
      <div className="min-h-screen flex items-center justify-center bg-slate-950 text-slate-300">
        <div className="flex items-center gap-3 text-sm text-rose-300">
          <ShieldAlert className="h-5 w-5" />
          <span>403 — Administrator role required. Redirecting...</span>
        </div>
      </div>
    );
  }

  const navItems = user.role === "admin" ? ADMIN_NAV_ITEMS : USER_NAV_ITEMS;

  async function handleLogout() {
    await logout();
    router.replace("/login");
  }

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col md:flex-row">
      {/* Sidebar */}
      <aside className="w-full md:w-64 bg-slate-900/90 border-b md:border-b-0 md:border-r border-slate-800 flex flex-col justify-between">
        <div>
          <div className="px-5 py-5 border-b border-slate-800 flex items-center gap-3">
            <div className="h-9 w-9 rounded-lg bg-emerald-500/15 border border-emerald-500/30 flex items-center justify-center">
              <ShieldCheck className="h-5 w-5 text-emerald-400" />
            </div>
            <div>
              <p className="text-sm font-semibold tracking-tight text-white">SecureVault</p>
              <p className="text-[11px] text-slate-400">AES-256-GCM • SHA-256</p>
            </div>
          </div>

          <nav className="p-3 space-y-1">
            {user.role === "admin" && (
              <p className="px-3 pb-1 text-[10px] font-semibold uppercase tracking-wider text-amber-400">
                Admin Console (RBAC)
              </p>
            )}
            {navItems.map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center justify-between px-3 py-2.5 rounded-lg text-sm font-medium transition-colors ${
                    active
                      ? "bg-emerald-500/15 text-emerald-300 border border-emerald-500/30"
                      : "text-slate-300 hover:bg-slate-800/70 hover:text-white border border-transparent"
                  }`}
                >
                  <span className="flex items-center gap-2.5">
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </span>
                  {item.badge && (
                    <span className="text-[10px] uppercase tracking-wider px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 border border-slate-700">
                      {item.badge}
                    </span>
                  )}
                </Link>
              );
            })}
          </nav>
        </div>

        <div className="p-4 border-t border-slate-800 space-y-3">
          <div className="px-2">
            <p className="text-xs font-medium text-white truncate">{user.username}</p>
            <p className="text-xs text-slate-400 truncate">{user.email}</p>
            <span className="inline-block mt-1.5 text-[10px] uppercase tracking-wider px-2 py-0.5 rounded-full bg-slate-800 text-emerald-300 border border-slate-700">
              Role: {user.role}
            </span>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg text-xs font-medium bg-slate-800 hover:bg-rose-500/15 hover:text-rose-300 hover:border-rose-500/30 border border-slate-700 text-slate-200 transition-colors cursor-pointer"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <main className="flex-1 min-w-0">
        <header className="px-6 py-5 border-b border-slate-800/80 bg-slate-900/40">
          <h1 className="text-xl font-semibold text-white">{title}</h1>
          {subtitle && <p className="text-sm text-slate-400 mt-0.5">{subtitle}</p>}
        </header>
        <div className="p-6 max-w-6xl mx-auto space-y-6">{children}</div>
      </main>
    </div>
  );
}
