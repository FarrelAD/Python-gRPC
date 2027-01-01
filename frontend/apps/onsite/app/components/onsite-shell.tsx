import { useEffect, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigation } from "react-router";
import {
  Activity,
  Download,
  LayoutDashboard,
  LogOut,
  Moon,
  Settings,
  Sun,
  Wifi,
  WifiOff,
  Zap,
} from "lucide-react";

import { Badge } from "@oyivolt/shared/components/ui/badge";
import { Button } from "@oyivolt/shared/components/ui/button";
import { Separator } from "@oyivolt/shared/components/ui/separator";
import { fetchReadiness } from "@oyivolt/shared/lib/api";
import { useAuth } from "@oyivolt/shared/lib/auth";
import { usePwa } from "@oyivolt/shared/lib/pwa";
import { useTheme } from "@oyivolt/shared/lib/theme";
import type { ReadinessResponse } from "@oyivolt/shared/lib/types";
import { cn } from "@oyivolt/shared/lib/utils";

const NAV_ITEMS = [
  { to: "/", label: "Local Site", icon: LayoutDashboard },
  { to: "/settings", label: "Settings", icon: Settings },
] as const;

export function OnsiteShell({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  const navigation = useNavigation();
  const isNavigating = navigation.state === "loading";
  const { theme, toggleTheme } = useTheme();
  const { canInstall, isInstalled, promptInstall } = usePwa();
  const { user, authRequired, logout } = useAuth();
  const [isOnline, setIsOnline] = useState(
    typeof navigator !== "undefined" ? navigator.onLine : true
  );
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null);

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

  return (
    <div className="min-h-screen flex flex-col bg-background text-foreground">
      <header className="sticky top-0 z-30 border-b bg-background/95 backdrop-blur">
        {isNavigating && (
          <div className="h-0.5 w-full animate-pulse bg-primary" />
        )}
        <div className="mx-auto flex h-14 max-w-7xl items-center justify-between gap-4 px-4 sm:px-6">
          <div className="flex items-center gap-6">
            <Link to="/" className="flex items-center gap-2 font-semibold">
              <div className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
                <Zap className="size-4" />
              </div>
              <span className="truncate">OyiVolt On-Site</span>
            </Link>

            <nav className="hidden md:flex items-center gap-1">
              {NAV_ITEMS.map(({ to, label, icon: Icon }) => {
                const active =
                  to === "/" ? pathname === "/" : pathname.startsWith(to);
                return (
                  <Button
                    key={to}
                    variant={active ? "secondary" : "ghost"}
                    size="sm"
                    render={<Link to={to} />}
                  >
                    <Icon data-icon="inline-start" />
                    {label}
                  </Button>
                );
              })}
            </nav>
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

            {authRequired && user && (
              <>
                <Badge variant="outline" className="hidden sm:inline-flex">
                  {user.username} ({user.role})
                </Badge>
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={logout}
                  aria-label="Sign out"
                >
                  <LogOut />
                </Button>
              </>
            )}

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

      <main className="mx-auto flex w-full max-w-7xl flex-1 flex-col gap-6 px-4 py-6 pb-20 sm:px-6 md:pb-8">
        {children}
      </main>

      <Separator className="hidden md:block" />
      <footer className="hidden md:block py-4 text-center text-xs text-muted-foreground">
        OyiVolt MBEM — Place 1 On-Site Building Portal
      </footer>

      <nav className="fixed inset-x-0 bottom-0 z-30 flex h-14 items-center justify-around border-t bg-background/95 backdrop-blur md:hidden">
        {NAV_ITEMS.map(({ to, label, icon: Icon }) => {
          const active =
            to === "/" ? pathname === "/" : pathname.startsWith(to);
          return (
            <Link
              key={to}
              to={to}
              className={cn(
                "flex flex-1 flex-col items-center justify-center gap-1 py-1 text-xs font-medium",
                active ? "text-primary" : "text-muted-foreground"
              )}
            >
              <Icon className="size-4" />
              <span>{label}</span>
            </Link>
          );
        })}
      </nav>
    </div>
  );
}
