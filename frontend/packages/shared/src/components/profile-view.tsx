import { useState, type FormEvent } from "react";
import { Building2, KeyRound, RefreshCw, Shield, User } from "lucide-react";
import { toast } from "sonner";

import { changeOwnPassword } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { SiteType } from "../lib/types";
import { Alert, AlertDescription, AlertTitle } from "./ui/alert";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "./ui/card";
import { Field, FieldDescription, FieldGroup, FieldLabel } from "./ui/field";
import { PasswordInput } from "./ui/password-input";
import { Spinner } from "./ui/spinner";

export function ProfileView({ site }: { site: SiteType }) {
  const { user, refreshAuth } = useAuth();
  const [refreshing, setRefreshing] = useState(false);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleRefresh = async () => {
    setRefreshing(true);
    try {
      await refreshAuth();
      toast.success("Profile refreshed");
    } catch (err) {
      toast.error(
        err instanceof Error ? err.message : "Failed to refresh profile"
      );
    } finally {
      setRefreshing(false);
    }
  };

  const handleChangePassword = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);

    if (newPassword !== confirmPassword) {
      setError("New password and confirmation do not match.");
      return;
    }

    setSaving(true);
    try {
      await changeOwnPassword(currentPassword, newPassword);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
      toast.success("Password updated successfully");
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to update password."
      );
    } finally {
      setSaving(false);
    }
  };

  const initials = (user?.username ?? "U").slice(0, 2).toUpperCase();

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">My Profile</h1>
          <p className="text-sm text-muted-foreground">
            View your account permissions and manage your personal credentials.
          </p>
        </div>

        <Button
          variant="outline"
          size="sm"
          disabled={refreshing}
          onClick={() => void handleRefresh()}
        >
          {refreshing ? (
            <Spinner data-icon="inline-start" />
          ) : (
            <RefreshCw data-icon="inline-start" />
          )}
          Refresh Profile
        </Button>
      </div>

      <div className="grid gap-6 md:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <User className="size-4" />
              Account Details
            </CardTitle>
            <CardDescription>
              Identity and building scope synced from your active session.
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-5">
            <div className="flex items-center gap-3">
              <div className="flex size-11 shrink-0 items-center justify-center rounded-full bg-primary text-sm font-semibold text-primary-foreground">
                {initials}
              </div>
              <div className="flex flex-col gap-1">
                <span className="text-base font-medium">
                  {user?.username ?? "Unknown"}
                </span>
                <div className="flex items-center gap-1.5">
                  <Shield className="size-3.5 text-muted-foreground" />
                  <Badge variant="secondary">{user?.role ?? "unknown"}</Badge>
                </div>
              </div>
            </div>

            <div className="flex flex-col gap-2">
              <span className="flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
                <Building2 className="size-3.5" />
                Allowed Buildings
              </span>
              <div className="flex flex-wrap gap-1.5">
                {(user?.allowed_buildings ?? []).length === 0 ? (
                  <span className="text-sm text-muted-foreground">
                    None assigned
                  </span>
                ) : (
                  user?.allowed_buildings.map((b) => (
                    <Badge key={b} variant="outline">
                      {b === "*" ? "All Buildings (*)" : b}
                    </Badge>
                  ))
                )}
              </div>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <KeyRound className="size-4" />
              Security &amp; Password
            </CardTitle>
            <CardDescription>
              Update the password used to sign in to your account.
            </CardDescription>
          </CardHeader>
          <CardContent>
            {site === "place1" ? (
              <Alert>
                <AlertTitle>Managed on Central Portal</AlertTitle>
                <AlertDescription>
                  This on-site node uses a synced user cache. Please change your
                  password on the Central (Place 2) portal so all buildings stay
                  in sync.
                </AlertDescription>
              </Alert>
            ) : (
              <form
                onSubmit={handleChangePassword}
                className="flex flex-col gap-4"
              >
                <FieldGroup>
                  <Field>
                    <FieldLabel htmlFor="current-password">
                      Current Password
                    </FieldLabel>
                    <PasswordInput
                      id="current-password"
                      autoComplete="current-password"
                      required
                      value={currentPassword}
                      onChange={(e) => setCurrentPassword(e.target.value)}
                    />
                  </Field>

                  <Field>
                    <FieldLabel htmlFor="new-password">New Password</FieldLabel>
                    <PasswordInput
                      id="new-password"
                      autoComplete="new-password"
                      required
                      minLength={4}
                      value={newPassword}
                      onChange={(e) => setNewPassword(e.target.value)}
                    />
                    <FieldDescription>
                      Must be at least 4 characters.
                    </FieldDescription>
                  </Field>

                  <Field>
                    <FieldLabel htmlFor="confirm-password">
                      Confirm New Password
                    </FieldLabel>
                    <PasswordInput
                      id="confirm-password"
                      autoComplete="new-password"
                      required
                      minLength={4}
                      value={confirmPassword}
                      onChange={(e) => setConfirmPassword(e.target.value)}
                    />
                  </Field>
                </FieldGroup>

                {error && (
                  <Alert variant="destructive">
                    <AlertTitle>Password Update Failed</AlertTitle>
                    <AlertDescription>{error}</AlertDescription>
                  </Alert>
                )}

                <Button type="submit" disabled={saving}>
                  {saving ? (
                    <Spinner data-icon="inline-start" />
                  ) : (
                    <KeyRound data-icon="inline-start" />
                  )}
                  {saving ? "Updating..." : "Update Password"}
                </Button>
              </form>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
