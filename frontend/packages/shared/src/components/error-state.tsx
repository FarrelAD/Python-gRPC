import { Link, isRouteErrorResponse } from "react-router";
import {
  AlertTriangle,
  Home,
  Lock,
  RefreshCw,
  SearchX,
  ServerCrash,
  ShieldAlert,
} from "lucide-react";

import { ApiError } from "../lib/api/client";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "./ui/card";

export interface ErrorInfo {
  status: number;
  title: string;
  description: string;
  stack?: string;
}

export function classifyError(error: unknown): ErrorInfo {
  if (isRouteErrorResponse(error)) {
    const status = error.status;
    if (status === 404) {
      return {
        status: 404,
        title: "Page Not Found",
        description:
          "The page or resource you requested does not exist or has been moved.",
      };
    }
    if (status === 403) {
      return {
        status: 403,
        title: "Access Forbidden",
        description:
          typeof error.data === "string" && error.data
            ? error.data
            : "Your account role does not have permission to view this page.",
      };
    }
    if (status === 401) {
      return {
        status: 401,
        title: "Authentication Required",
        description: "Your session has expired or you need to sign in.",
      };
    }
    return {
      status,
      title: error.statusText || `Error ${status}`,
      description:
        typeof error.data === "string" && error.data
          ? error.data
          : "An unexpected server or routing error occurred.",
    };
  }

  if (error instanceof ApiError) {
    if (error.status === 404) {
      return {
        status: 404,
        title: "Resource Not Found",
        description: error.detail,
      };
    }
    if (error.status === 403) {
      return {
        status: 403,
        title: "Access Forbidden",
        description: error.detail,
      };
    }
    if (error.status === 401) {
      return {
        status: 401,
        title: "Session Expired",
        description: error.detail,
      };
    }
    if (error.status === 503) {
      return {
        status: 503,
        title: "Backend Service Unavailable",
        description:
          error.detail ||
          "Ensure the backend server is running or check Settings.",
      };
    }
    return {
      status: error.status,
      title: `Server Error (${error.status})`,
      description: error.detail,
    };
  }

  if (error instanceof Error) {
    const isNetworkError =
      error.name === "TypeError" && /fetch|network/i.test(error.message ?? "");
    if (isNetworkError) {
      return {
        status: 503,
        title: "Backend Service Unavailable",
        description:
          "Cannot connect to the backend API. Ensure the backend server is running or check Settings.",
      };
    }
    return {
      status: 500,
      title: "Unexpected Application Error",
      description: error.message || "An unexpected error occurred.",
      stack: import.meta.env.DEV ? error.stack : undefined,
    };
  }

  return {
    status: 500,
    title: "Unexpected Error",
    description: "An unknown error occurred.",
  };
}

function ErrorIcon({ status }: { status: number }) {
  if (status === 404)
    return <SearchX className="size-6 text-muted-foreground" />;
  if (status === 403)
    return <ShieldAlert className="size-6 text-destructive" />;
  if (status === 401) return <Lock className="size-6 text-muted-foreground" />;
  if (status >= 500) return <ServerCrash className="size-6 text-destructive" />;
  return <AlertTriangle className="size-6 text-destructive" />;
}

export function ErrorState({
  status = 500,
  title,
  description,
  stack,
  onRetry,
}: ErrorInfo & { onRetry?: () => void }) {
  return (
    <div className="mx-auto flex w-full max-w-lg flex-1 flex-col justify-center py-10">
      <Card>
        <CardHeader className="items-center text-center">
          <div className="mb-2 flex size-12 items-center justify-center rounded-full border bg-muted">
            <ErrorIcon status={status} />
          </div>
          <Badge
            variant={
              status >= 500 || status === 403 ? "destructive" : "secondary"
            }
          >
            HTTP {status}
          </Badge>
          <CardTitle className="pt-1 text-xl">{title}</CardTitle>
          <CardDescription>{description}</CardDescription>
        </CardHeader>

        {stack && (
          <CardContent>
            <pre className="max-h-48 overflow-auto rounded-md border bg-muted p-3 text-xs">
              <code>{stack}</code>
            </pre>
          </CardContent>
        )}

        <CardFooter className="flex flex-wrap justify-center gap-2">
          {status === 401 ? (
            <Button render={<Link to="/login" />}>
              <Lock data-icon="inline-start" />
              Sign In
            </Button>
          ) : (
            <Button render={<Link to="/" />}>
              <Home data-icon="inline-start" />
              Back to Dashboard
            </Button>
          )}
          {status >= 500 && (
            <Button
              variant="outline"
              onClick={onRetry ?? (() => window.location.reload())}
            >
              <RefreshCw data-icon="inline-start" />
              Retry
            </Button>
          )}
        </CardFooter>
      </Card>
    </div>
  );
}

export function RouteErrorView({ error }: { error: unknown }) {
  const info = classifyError(error);
  return <ErrorState {...info} />;
}
