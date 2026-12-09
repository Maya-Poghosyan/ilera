"use client";

import { Logo } from "@/components/logo";
import { DashboardNav } from "@/components/dashboard-nav";
import { RequireAuth } from "@/features/accounts/require-auth";
import { useAuth } from "@/features/accounts/auth-context";
import { Button } from "@/components/ui/button";
import { LogOut } from "lucide-react";

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  return (
    <RequireAuth>
      <DashboardShell>{children}</DashboardShell>
    </RequireAuth>
  );
}

function DashboardShell({ children }: { children: React.ReactNode }) {
  const { user, logout } = useAuth();

  return (
    <div className="flex min-h-full flex-1 flex-col sm:flex-row">
      <aside className="flex w-full shrink-0 flex-col border-b border-sidebar-border bg-sidebar p-3 sm:w-52 sm:border-r sm:border-b-0 sm:p-4 lg:w-60">
        <div className="mb-6 px-1">
          <Logo size="lg" />
        </div>
        <DashboardNav />
        <div className="mt-5 border-t border-sidebar-border pt-4">
          <div className="px-1 text-sm text-foreground/80 truncate">
            {user?.email}
          </div>
          <Button
            variant="ghost"
            size="sm"
            className="mt-1 w-full justify-start gap-2 text-muted-foreground"
            onClick={logout}
          >
            <LogOut className="size-3.5" />
            Sign out
          </Button>
        </div>
      </aside>
      <div className="min-w-0 flex-1 bg-white p-4 sm:p-6 lg:p-8 dark:bg-background">
        <div className="mx-auto max-w-7xl">{children}</div>
      </div>
    </div>
  );
}
