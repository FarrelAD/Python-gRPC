import "@oyivolt/shared/app.css";

import { Links, Meta, Outlet, Scripts, ScrollRestoration } from "react-router";

import { RouteErrorView } from "@oyivolt/shared/components/error-state";

import { Toaster } from "@oyivolt/shared/components/ui/sonner";
import { Spinner } from "@oyivolt/shared/components/ui/spinner";
import { TooltipProvider } from "@oyivolt/shared/components/ui/tooltip";
import { AuthProvider } from "@oyivolt/shared/lib/auth";
import { PwaProvider } from "@oyivolt/shared/lib/pwa";
import { QueryProvider } from "@oyivolt/shared/lib/query";
import { ThemeProvider } from "@oyivolt/shared/lib/theme";

import type { Route } from "./+types/root";
import { CentralShell } from "./components/central-shell";

export const links: Route.LinksFunction = () => [
  { rel: "icon", href: "/icons/icon.svg", type: "image/svg+xml" },
  { rel: "apple-touch-icon", href: "/icons/apple-touch-icon.png" },
  { rel: "manifest", href: "/manifest.webmanifest" },
];

export function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <meta charSet="utf-8" />
        <meta
          name="viewport"
          content="width=device-width, initial-scale=1, viewport-fit=cover"
        />
        <meta name="theme-color" content="#0f172a" />
        <title>OyiVolt Central — Multi-Building Energy Platform</title>
        <Meta />
        <Links />
      </head>
      <body>
        <ThemeProvider>
          <QueryProvider>
            <PwaProvider>
              <AuthProvider>
                <TooltipProvider>{children}</TooltipProvider>
              </AuthProvider>
            </PwaProvider>
            <Toaster />
          </QueryProvider>
        </ThemeProvider>
        <ScrollRestoration />
        <Scripts />
      </body>
    </html>
  );
}

export function HydrateFallback() {
  return (
    <div className="flex min-h-screen items-center justify-center gap-2 text-sm text-muted-foreground">
      <Spinner />
      <span>Loading OyiVolt Central...</span>
    </div>
  );
}

export default function App() {
  return (
    <CentralShell>
      <Outlet />
    </CentralShell>
  );
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  return (
    <main className="mx-auto flex min-h-screen max-w-2xl flex-col justify-center p-6">
      <RouteErrorView error={error} />
    </main>
  );
}
