import type { ReactNode } from "react";
import { LayoutDashboard, Settings, User, Users } from "lucide-react";

import {
  AppShell,
  type AppNavItem,
} from "@oyivolt/shared/components/app-shell";
import { useAuth } from "@oyivolt/shared/lib/auth";

export function CentralShell({ children }: { children: ReactNode }) {
  const { user } = useAuth();

  const navItems: AppNavItem[] = [
    { to: "/", label: "Fleet", icon: LayoutDashboard },
    ...(user?.role === "admin"
      ? [{ to: "/admin/users", label: "Users", icon: Users }]
      : []),
    { to: "/profile", label: "Profile", icon: User },
    { to: "/settings", label: "Settings", icon: Settings },
  ];

  return (
    <AppShell
      brandTitle="OyiVolt Central"
      brandSubtitle="Central • HQ / Data Center"
      footerText="OyiVolt MBEM — Central Multi-Building Platform"
      navItems={navItems}
    >
      {children}
    </AppShell>
  );
}
