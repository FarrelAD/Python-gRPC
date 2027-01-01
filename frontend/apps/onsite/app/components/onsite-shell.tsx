import type { ReactNode } from "react";
import { LayoutDashboard, Settings } from "lucide-react";

import {
  AppShell,
  type AppNavItem,
} from "@oyivolt/shared/components/app-shell";

const NAV_ITEMS: readonly AppNavItem[] = [
  { to: "/", label: "Local Site", icon: LayoutDashboard },
  { to: "/settings", label: "Settings", icon: Settings },
];

export function OnsiteShell({ children }: { children: ReactNode }) {
  return (
    <AppShell
      brandTitle="OyiVolt On-Site"
      brandSubtitle="Place 1 • Local Site"
      footerText="OyiVolt MBEM — Place 1 On-Site Building Portal"
      navItems={NAV_ITEMS}
    >
      {children}
    </AppShell>
  );
}
