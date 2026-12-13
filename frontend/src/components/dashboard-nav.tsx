"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { CalendarDays, ClipboardList, FileText, ListChecks, type LucideIcon } from "lucide-react";

import { cn } from "@/lib/utils";

const nav: { href: string; label: string; icon: LucideIcon }[] = [
  { href: "/dashboard/applications", label: "Applications", icon: ClipboardList },
  { href: "/dashboard", label: "Care Calendar", icon: CalendarDays },
  { href: "/dashboard/records", label: "Records & Renewal", icon: ListChecks },
  { href: "/dashboard/documents", label: "Documents", icon: FileText },
];

export function DashboardNav() {
  const pathname = usePathname();
  return (
    <nav className="space-y-1">
      {nav.map((item) => {
        const active = item.href === "/dashboard"
          ? pathname === "/dashboard"
          : pathname.startsWith(item.href);
        return (
          <Link
            key={item.href}
            href={item.href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "group flex items-center gap-2.5 rounded-md px-3 py-2 text-sm font-medium transition-[background-color,color,transform] duration-200 motion-safe:hover:translate-x-1",
              active
                ? "bg-sidebar-accent text-sidebar-accent-foreground"
                : "text-sidebar-foreground/80 hover:bg-sidebar-accent/70 hover:text-sidebar-foreground",
            )}
          >
            <item.icon className="size-4 shrink-0 motion-safe:transition-transform motion-safe:duration-200 motion-safe:group-hover:scale-105" />
            {item.label}
          </Link>
        );
      })}
    </nav>
  );
}
