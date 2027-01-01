import { useEffect, useState, type FormEvent } from "react";
import {
  CheckCircle2,
  Download,
  RefreshCw,
  ShieldCheck,
  Smartphone,
} from "lucide-react";

import {
  Alert,
  AlertDescription,
  AlertTitle,
} from "@oyivolt/shared/components/ui/alert";
import { Badge } from "@oyivolt/shared/components/ui/badge";
import { Button } from "@oyivolt/shared/components/ui/button";
import { toast } from "@oyivolt/shared/components/ui/sonner";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@oyivolt/shared/components/ui/card";
import {
  Field,
  FieldDescription,
  FieldGroup,
  FieldLabel,
} from "@oyivolt/shared/components/ui/field";
import { Input } from "@oyivolt/shared/components/ui/input";
import {
  fetchReadiness,
  getApiBaseUrl,
  setApiBaseUrl,
} from "@oyivolt/shared/lib/api";
import { useAuth } from "@oyivolt/shared/lib/auth";
import { usePwa } from "@oyivolt/shared/lib/pwa";
import { useTheme } from "@oyivolt/shared/lib/theme";
import type { ReadinessResponse } from "@oyivolt/shared/lib/types";

export function meta() {
  return [{ title: "Settings | OyiVolt On-Site" }];
}

export default function OnsiteSettingsPage() {
  const { theme, setTheme } = useTheme();
  const { canInstall, isInstalled, swStatus, promptInstall } = usePwa();
  const { refreshAuth } = useAuth();
  const [baseUrl, setBaseUrl] = useState("");
  const [savedNotice, setSavedNotice] = useState(false);
  const [readiness, setReadiness] = useState<ReadinessResponse | null>(null);
  const [healthError, setHealthError] = useState<string | null>(null);

  const checkHealth = async () => {
    setHealthError(null);
    try {
      setReadiness(await fetchReadiness());
    } catch (err) {
      setReadiness(null);
      setHealthError(
        err instanceof Error ? err.message : "Health check failed"
      );
    }
  };

  useEffect(() => {
    setBaseUrl(getApiBaseUrl());
    void checkHealth();
  }, []);

  const handleSave = (e: FormEvent) => {
    e.preventDefault();
    setApiBaseUrl(baseUrl);
    setSavedNotice(true);
    toast.success("On-site connection settings saved");
    void checkHealth();
    void refreshAuth();
    window.setTimeout(() => setSavedNotice(false), 3000);
  };

  return (
    <div className="flex flex-col gap-6 max-w-3xl">
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
        <p className="text-sm text-muted-foreground">
          Place 1 On-Site connection, appearance, and PWA diagnostics.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <ShieldCheck className="size-4" />
            On-Site API Endpoint
          </CardTitle>
          <CardDescription>
            Leave empty to use same-origin <code>/api</code> and{" "}
            <code>/health</code> routes.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleSave} className="flex flex-col gap-4">
            <FieldGroup>
              <Field>
                <FieldLabel htmlFor="api-base-url">
                  API Base URL (Optional)
                </FieldLabel>
                <Input
                  id="api-base-url"
                  placeholder="https://bldg-01.local"
                  value={baseUrl}
                  onChange={(e) => setBaseUrl(e.target.value)}
                />
                <FieldDescription>
                  Defaults to current origin when empty.
                </FieldDescription>
              </Field>
            </FieldGroup>
            <div className="flex items-center gap-3">
              <Button type="submit">Save</Button>
              {savedNotice && (
                <span className="flex items-center gap-1 text-sm text-muted-foreground">
                  <CheckCircle2 className="size-4" />
                  Saved
                </span>
              )}
            </div>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Appearance</CardTitle>
        </CardHeader>
        <CardContent className="flex items-center gap-2">
          <Button
            variant={theme === "light" ? "default" : "outline"}
            size="sm"
            onClick={() => setTheme("light")}
          >
            Light
          </Button>
          <Button
            variant={theme === "dark" ? "default" : "outline"}
            size="sm"
            onClick={() => setTheme("dark")}
          >
            Dark
          </Button>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <div className="flex items-center justify-between">
            <CardTitle className="flex items-center gap-2 text-base">
              <Smartphone className="size-4" />
              Diagnostics &amp; PWA Status
            </CardTitle>
            <Button
              variant="outline"
              size="sm"
              onClick={() => void checkHealth()}
            >
              <RefreshCw data-icon="inline-start" />
              Test API
            </Button>
          </div>
        </CardHeader>
        <CardContent className="flex flex-col gap-3 text-sm">
          <div className="flex items-center justify-between">
            <span className="text-muted-foreground">Service Worker</span>
            <Badge variant="secondary">{swStatus}</Badge>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-muted-foreground">Display Mode</span>
            <Badge variant="outline">
              {isInstalled ? "Standalone PWA" : "Browser Tab"}
            </Badge>
          </div>
          <div className="flex items-center justify-between">
            <span className="text-muted-foreground">Backend Readiness</span>
            <Badge
              variant={
                readiness?.status === "ready"
                  ? "default"
                  : readiness?.status === "degraded"
                    ? "secondary"
                    : "destructive"
              }
            >
              {readiness ? readiness.status : "unreachable"}
            </Badge>
          </div>
          {!isInstalled && (
            <div className="pt-2">
              <Button
                variant={canInstall ? "default" : "outline"}
                size="sm"
                onClick={() => void promptInstall()}
              >
                <Download data-icon="inline-start" />
                {canInstall ? "Install App" : "How to Install App"}
              </Button>
            </div>
          )}
          {healthError && (
            <Alert variant="destructive">
              <AlertTitle>Backend Check Failed</AlertTitle>
              <AlertDescription>{healthError}</AlertDescription>
            </Alert>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
