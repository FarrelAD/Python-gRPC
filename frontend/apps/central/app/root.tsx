import "@oyivolt/shared/app.css";

import { useEffect } from "react";
import {
  isRouteErrorResponse,
  Links,
  Meta,
  Outlet,
  Scripts,
  ScrollRestoration,
  useLocation,
  useNavigate,
} from "react-router";

import { Toaster } from "@oyivolt/shared/components/ui/sonner";
import { TooltipProvider } from "@oyivolt/shared/components/ui/tooltip";
import { AuthProvider, useAuth } from "@oyivolt/shared/lib/auth";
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

function AuthGate({ children }: { children: React.ReactNode }) {
  const { authRequired, user, loading } = useAuth();
  const { pathname } = useLocation();
  const navigate = useNavigate();

  useEffect(() => {
    if (
      !loading &&
      authRequired &&
      !user &&
      pathname !== "/login" &&
      pathname !== "/settings"
    ) {
      navigate("/login", { replace: true });
    }
  }, [loading, authRequired, user, pathname, navigate]);

  return <>{children}</>;
}

export default function App() {
  return (
    <AuthGate>
      <CentralShell>
        <Outlet />
      </CentralShell>
    </AuthGate>
  );
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  let message = "Oops!";
  let details = "An unexpected error occurred.";
  if (isRouteErrorResponse(error)) {
    message = error.status === 404 ? "404" : "Error";
    details =
      error.status === 404
        ? "The requested page could not be found."
        : error.statusText || details;
  } else if (import.meta.env.DEV && error instanceof Error) {
    details = error.message;
  }
  return (
    <main className="mx-auto flex max-w-2xl flex-col gap-4 p-6">
      <h1 className="text-2xl font-bold">{message}</h1>
      <p className="text-muted-foreground">{details}</p>
    </main>
  );
}
