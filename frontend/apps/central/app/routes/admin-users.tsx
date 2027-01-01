import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Plus, Trash2, Users } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@oyivolt/shared/components/ui/alert";
import { Badge } from "@oyivolt/shared/components/ui/badge";
import { Button } from "@oyivolt/shared/components/ui/button";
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
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@oyivolt/shared/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@oyivolt/shared/components/ui/table";
import {
  createAdminUser,
  deleteAdminUser,
  fetchAdminUsers,
  updateAdminUser,
} from "@oyivolt/shared/lib/api";
import type { UserRole, UserSummary } from "@oyivolt/shared/lib/types";

export default function AdminUsersPage() {
  const [users, setUsers] = useState<UserSummary[]>([]);
  const [error, setError] = useState<string | null>(null);

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<UserRole>("operator");
  const [buildingsCsv, setBuildingsCsv] = useState("*");
  const [submitting, setSubmitting] = useState(false);

  const loadUsers = useCallback(async () => {
    try {
      setError(null);
      setUsers(await fetchAdminUsers());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load users.");
    }
  }, []);

  useEffect(() => {
    void loadUsers();
  }, [loadUsers]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      const allowed_buildings = buildingsCsv
        .split(",")
        .map((s) => s.trim())
        .filter(Boolean);
      await createAdminUser({
        username,
        password,
        role,
        allowed_buildings: allowed_buildings.length ? allowed_buildings : ["*"],
      });
      setUsername("");
      setPassword("");
      await loadUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create user.");
    } finally {
      setSubmitting(false);
    }
  };

  const handleToggleActive = async (u: UserSummary) => {
    try {
      await updateAdminUser(u.username, { is_active: !u.is_active });
      await loadUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update user.");
    }
  };

  const handleDelete = async (target: string) => {
    try {
      await deleteAdminUser(target);
      await loadUsers();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete user.");
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">
          User Management
        </h1>
        <p className="text-sm text-muted-foreground">
          Manage accounts synced to Place 1 building sites over REST. Building
          Managers and Operators are restricted to Place 1 local portals.
        </p>
      </div>

      {error && (
        <Alert variant="destructive">
          <AlertTitle>Admin Action Error</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Plus className="size-4" />
            Create User
          </CardTitle>
          <CardDescription>
            Assign role and allowed building IDs (e.g. <code>BLDG-01</code> or{" "}
            <code>*</code> for all).
          </CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={handleCreate} className="flex flex-col gap-4">
            <FieldGroup className="grid gap-4 sm:grid-cols-2">
              <Field>
                <FieldLabel htmlFor="new-username">Username</FieldLabel>
                <Input
                  id="new-username"
                  required
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                />
              </Field>

              <Field>
                <FieldLabel htmlFor="new-password">Password</FieldLabel>
                <Input
                  id="new-password"
                  type="password"
                  required
                  minLength={4}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                />
              </Field>

              <Field>
                <FieldLabel>Role</FieldLabel>
                <Select
                  value={role}
                  onValueChange={(val) => {
                    if (
                      val === "admin" ||
                      val === "company_manager" ||
                      val === "building_manager" ||
                      val === "operator"
                    ) {
                      setRole(val);
                    }
                  }}
                >
                  <SelectTrigger>
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectGroup>
                      <SelectItem value="operator">
                        Operator (Place 1 all/assigned buildings)
                      </SelectItem>
                      <SelectItem value="building_manager">
                        Building Manager (Place 1 assigned building only)
                      </SelectItem>
                      <SelectItem value="company_manager">
                        Company Manager (Place 1 &amp; Place 2)
                      </SelectItem>
                      <SelectItem value="admin">
                        Admin (Full system)
                      </SelectItem>
                    </SelectGroup>
                  </SelectContent>
                </Select>
              </Field>

              <Field>
                <FieldLabel htmlFor="new-buildings">
                  Allowed Buildings (comma-separated)
                </FieldLabel>
                <Input
                  id="new-buildings"
                  value={buildingsCsv}
                  onChange={(e) => setBuildingsCsv(e.target.value)}
                />
                <FieldDescription>
                  Use <code>*</code> for operators, or e.g.{" "}
                  <code>BLDG-01</code> for a building manager.
                </FieldDescription>
              </Field>
            </FieldGroup>

            <div>
              <Button type="submit" disabled={submitting}>
                <Plus data-icon="inline-start" />
                {submitting ? "Creating..." : "Create User"}
              </Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2 text-base">
            <Users className="size-4 text-muted-foreground" />
            Accounts ({users.length})
          </CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Username</TableHead>
                <TableHead>Role</TableHead>
                <TableHead>Allowed Buildings</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {users.map((u) => (
                <TableRow key={u.username}>
                  <TableCell className="font-medium">{u.username}</TableCell>
                  <TableCell>
                    <Badge variant="outline">{u.role}</Badge>
                  </TableCell>
                  <TableCell className="text-xs">
                    {u.allowed_buildings.join(", ")}
                  </TableCell>
                  <TableCell>
                    <Badge variant={u.is_active ? "default" : "secondary"}>
                      {u.is_active ? "Active" : "Disabled"}
                    </Badge>
                  </TableCell>
                  <TableCell className="text-right">
                    <div className="flex justify-end gap-2">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => void handleToggleActive(u)}
                      >
                        {u.is_active ? "Disable" : "Enable"}
                      </Button>
                      <Button
                        variant="ghost"
                        size="icon"
                        onClick={() => void handleDelete(u.username)}
                        aria-label={`Delete ${u.username}`}
                      >
                        <Trash2 />
                      </Button>
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
