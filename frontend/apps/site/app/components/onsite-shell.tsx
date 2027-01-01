import type { ReactNode } from "react";
import { LayoutDashboard, Settings, User } from "lucide-react";

import {
  AppShell,
  type AppNavItem,
} from "@oyivolt/shared/components/app-shell";

const NAV_ITEMS: readonly AppNavItem[] = [
  { to: "/", label: "Local Site", icon: LayoutDashboard },
  { to: "/profile", label: "Profile", icon: User },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function OnsiteShell({ children }: { children: ReactNode }) {
  return (
    <AppShell
      brandTitle="OyiVolt Site"
      brandSubtitle="Building Local Site"
      footerText="OyiVolt MBEM — Site Building Portal"
      navItems={NAV_ITEMS}
    >
      {children}
    </AppShell>
  );
}
