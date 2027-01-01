import { useEffect, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigation } from "react-router";
import {
  Activity,
  Download,
  LogOut,
  Moon,
  Sun,
  Wifi,
  WifiOff,
  Zap,
  type LucideIcon,
} from "lucide-react";

import { fetchReadiness } from "../lib/api";
import { useAuth } from "../lib/auth";
import { usePwa } from "../lib/pwa";
import { useTheme } from "../lib/theme";
import type { ReadinessResponse } from "../lib/types";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "./ui/dialog";
import { Separator } from "./ui/separator";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarRail,
  SidebarTrigger,
} from "./ui/sidebar";

export interface AppNavItem {
  to: string;
  label: string;
  icon: LucideIcon;
}

export interface AppShellProps {
  brandTitle: string;
  brandSubtitle: string;
  footerText: string;
  navItems: readonly AppNavItem[];
  children: ReactNode;
}

/** Shared application shell with a collapsible shadcn/ui sidebar and top status bar. */
export function AppShell({
  brandTitle,
  brandSubtitle,
  footerText,
  navItems,
  children,
}: AppShellProps) {
  const { pathname } = useLocation();
  const navigation = useNavigation();
  const isNavigating = navigation.state === "loading";
  const { theme, toggleTheme } = useTheme();
  const { canInstall, isInstalled, promptInstall } = usePwa();
  const { user, logout } = useAuth();
  const [isOnline, setIsOnline] = useState(
    typeof navigator !== "undefined" ? navigator.onLine : true
  );
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null);
  const [logoutConfirmOpen, setLogoutConfirmOpen] = useState(false);

  useEffect(() => {
    const onOnline = () => setIsOnline(true);
    const onOffline = () => setIsOnline(false);
    window.addEventListener("online", onOnline);
    window.addEventListener("offline", onOffline);
    return () => {
      window.removeEventListener("online", onOnline);
      window.removeEventListener("offline", onOffline);
    };
  }, []);

  useEffect(() => {
    let active = true;
    const check = async () => {
      try {
        const res = await fetchReadiness();
        if (active) setReadiness(res);
      } catch {
        if (active) setReadiness(null);
      }
    };
    void check();
    const id = window.setInterval(() => void check(), 30000);
    return () => {
      active = false;
      window.clearInterval(id);
    };
  }, []);

  const isLoginRoute = pathname === "/login";
  if (isLoginRoute) {
    return (
      <div className="flex min-h-svh flex-col bg-background text-foreground">
        <main className="mx-auto flex w-full max-w-7xl flex-1 flex-col justify-center px-4 py-6 sm:px-6">
          {children}
        </main>
      </div>
    );
  }

  const activeNav = navItems.find(({ to }) =>
    to === "/" ? pathname === "/" : pathname.startsWith(to)
  );

  return (
    <SidebarProvider>
      <Sidebar collapsible="icon">
        <SidebarHeader>
          <SidebarMenu>
            <SidebarMenuItem>
              <SidebarMenuButton
                size="lg"
                tooltip={brandTitle}
                render={<Link to="/" />}
              >
                <div className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground">
                  <Zap className="size-4" />
                </div>
                <div className="grid flex-1 text-left text-sm leading-tight">
                  <span className="truncate font-semibold">{brandTitle}</span>
                  <span className="truncate text-xs text-muted-foreground">
                    {brandSubtitle}
                  </span>
                </div>
              </SidebarMenuButton>
            </SidebarMenuItem>
          </SidebarMenu>
        </SidebarHeader>

        <SidebarContent>
          <SidebarGroup>
            <SidebarGroupLabel>Navigation</SidebarGroupLabel>
            <SidebarGroupContent>
              <SidebarMenu>
                {navItems.map(({ to, label, icon: Icon }) => {
                  const active =
                    to === "/" ? pathname === "/" : pathname.startsWith(to);
                  return (
                    <SidebarMenuItem key={to}>
                      <SidebarMenuButton
                        isActive={active}
                        tooltip={label}
                        render={<Link to={to} />}
                      >
                        <Icon />
                        <span>{label}</span>
                      </SidebarMenuButton>
                    </SidebarMenuItem>
                  );
                })}
              </SidebarMenu>
            </SidebarGroupContent>
          </SidebarGroup>
        </SidebarContent>

        {user && (
          <SidebarFooter>
            <SidebarMenu>
              <SidebarMenuItem>
                <SidebarMenuButton
                  tooltip={`Sign out (${user.username})`}
                  onClick={() => setLogoutConfirmOpen(true)}
                >
                  <LogOut />
                  <span className="truncate">
                    {user.username} ({user.role})
                  </span>
                </SidebarMenuButton>
              </SidebarMenuItem>
            </SidebarMenu>
          </SidebarFooter>
        )}

        <SidebarRail />
      </Sidebar>

      <SidebarInset>
        <header className="sticky top-0 z-30 border-b bg-background/95 backdrop-blur">
          {isNavigating && (
            <div className="h-0.5 w-full animate-pulse bg-primary" />
          )}
          <div className="flex h-14 items-center justify-between gap-4 px-4 sm:px-6">
            <div className="flex items-center gap-2">
              <SidebarTrigger />
              <Separator orientation="vertical" className="h-4" />
              <span className="truncate text-sm font-medium">
                {activeNav?.label ?? brandTitle}
              </span>
            </div>

            <div className="flex items-center gap-2">
              {!isOnline && (
                <Badge variant="destructive">
                  <WifiOff className="size-3" />
                  Offline
                </Badge>
              )}

              <Badge
                variant={
                  readiness?.status === "ready"
                    ? "secondary"
                    : readiness?.status === "degraded"
                      ? "outline"
                      : "destructive"
                }
              >
                {readiness ? (
                  <Activity className="size-3" />
                ) : (
                  <Wifi className="size-3" />
                )}
                <span className="hidden sm:inline">
                  {readiness ? readiness.status : "offline"}
                </span>
              </Badge>

              {!isInstalled && (
                <Button
                  variant={canInstall ? "default" : "outline"}
                  size="sm"
                  onClick={() => void promptInstall()}
                >
                  <Download data-icon="inline-start" />
                  <span className="hidden sm:inline">Install</span>
                </Button>
              )}

              <Button
                variant="ghost"
                size="icon"
                onClick={toggleTheme}
                aria-label="Toggle theme"
              >
                {theme === "light" ? <Moon /> : <Sun />}
              </Button>
            </div>
          </div>
        </header>

        <main className="mx-auto flex w-full max-w-7xl flex-1 flex-col gap-6 px-4 py-6 sm:px-6">
          {children}
        </main>

        <Separator />
        <footer className="py-4 text-center text-xs text-muted-foreground">
          {footerText}
        </footer>
      </SidebarInset>

      <Dialog open={logoutConfirmOpen} onOpenChange={setLogoutConfirmOpen}>
        <DialogContent showCloseButton={false}>
          <DialogHeader>
            <DialogTitle>Sign out?</DialogTitle>
            <DialogDescription>
              Are you sure you want to sign out of{" "}
              <span className="font-medium text-foreground">
                {user?.username ?? "your account"}
              </span>
              ?
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              variant="outline"
              onClick={() => setLogoutConfirmOpen(false)}
            >
              Cancel
            </Button>
            <Button
              variant="destructive"
              onClick={() => {
                setLogoutConfirmOpen(false);
                logout();
              }}
            >
              <LogOut data-icon="inline-start" />
              Sign out
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </SidebarProvider>
  );
}
