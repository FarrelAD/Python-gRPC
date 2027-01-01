import { useMemo, useState, type FormEvent } from "react";
import { Plus, Trash2, Users } from "lucide-react";

import {
  DataTable,
  SortableHeader,
  type ColumnDef,
} from "@oyivolt/shared/components/data-table";
import { RouteErrorView } from "@oyivolt/shared/components/error-state";
import type { Route } from "./+types/admin-users";
import {
  Alert,
  AlertDescription,
  AlertTitle,
} from "@oyivolt/shared/components/ui/alert";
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
import { PasswordInput } from "@oyivolt/shared/components/ui/password-input";
import { Input } from "@oyivolt/shared/components/ui/input";
import {
  Select,
  SelectContent,
  SelectGroup,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@oyivolt/shared/components/ui/select";
import { toast } from "@oyivolt/shared/components/ui/sonner";
import {
  createAdminUser,
  deleteAdminUser,
  fetchAdminUsers,
  updateAdminUser,
} from "@oyivolt/shared/lib/api";
import {
  prefetchRouteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from "@oyivolt/shared/lib/query";
import { requireAdmin } from "@oyivolt/shared/lib/route-guards";
import type { UserRole, UserSummary } from "@oyivolt/shared/lib/types";

export function meta() {
  return [{ title: "User Management | OyiVolt Central" }];
}

export async function clientLoader() {
  await requireAdmin();
  await prefetchRouteQuery({
    queryKey: ["central", "admin", "users"],
    queryFn: fetchAdminUsers,
  });
  return null;
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  return <RouteErrorView error={error} />;
}

export default function AdminUsersPage() {
  const queryClient = useQueryClient();

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<UserRole>("operator");
  const [buildingsCsv, setBuildingsCsv] = useState("*");

  const usersQuery = useQuery({
    queryKey: ["central", "admin", "users"],
    queryFn: fetchAdminUsers,
  });

  const createMutation = useMutation({
    mutationFn: createAdminUser,
    onSuccess: (created) => {
      toast.success(`User '${created.username}' created`);
      setUsername("");
      setPassword("");
      void queryClient.invalidateQueries({
        queryKey: ["central", "admin", "users"],
      });
    },
    onError: (err) => {
      toast.error(
        err instanceof Error ? err.message : "Failed to create user."
      );
    },
  });

  const toggleMutation = useMutation({
    mutationFn: (u: UserSummary) =>
      updateAdminUser(u.username, { is_active: !u.is_active }),
    onSuccess: (updated) => {
      toast.success(
        `User '${updated.username}' ${updated.is_active ? "enabled" : "disabled"}`
      );
      void queryClient.invalidateQueries({
        queryKey: ["central", "admin", "users"],
      });
    },
    onError: (err) => {
      toast.error(
        err instanceof Error ? err.message : "Failed to update user."
      );
    },
  });

  const deleteMutation = useMutation({
    mutationFn: deleteAdminUser,
    onSuccess: () => {
      toast.success("User deleted");
      void queryClient.invalidateQueries({
        queryKey: ["central", "admin", "users"],
      });
    },
    onError: (err) => {
      toast.error(
        err instanceof Error ? err.message : "Failed to delete user."
      );
    },
  });

  const handleCreate = (e: FormEvent) => {
    e.preventDefault();
    const allowed_buildings = buildingsCsv
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    createMutation.mutate({
      username,
      password,
      role,
      allowed_buildings: allowed_buildings.length ? allowed_buildings : ["*"],
    });
  };

  const columns = useMemo<ColumnDef<UserSummary>[]>(
    () => [
      {
        accessorKey: "username",
        header: ({ column }) => (
          <SortableHeader
            label="Username"
            onClick={() => column.toggleSorting(column.getIsSorted() === "asc")}
          />
        ),
        cell: ({ row }) => (
          <span className="font-medium">{row.original.username}</span>
        ),
      },
      {
        accessorKey: "role",
        header: ({ column }) => (
          <SortableHeader
            label="Role"
            onClick={() => column.toggleSorting(column.getIsSorted() === "asc")}
          />
        ),
        cell: ({ row }) => <Badge variant="outline">{row.original.role}</Badge>,
      },
      {
        id: "allowed_buildings",
        header: "Allowed Buildings",
        cell: ({ row }) => (
          <span className="text-xs">
            {row.original.allowed_buildings.join(", ")}
          </span>
        ),
      },
      {
        accessorKey: "is_active",
        header: "Status",
        cell: ({ row }) => (
          <Badge variant={row.original.is_active ? "default" : "secondary"}>
            {row.original.is_active ? "Active" : "Disabled"}
          </Badge>
        ),
      },
      {
        id: "actions",
        header: () => <div className="text-right">Actions</div>,
        cell: ({ row }) => {
          const u = row.original;
          return (
            <div className="flex justify-end gap-2">
              <Button
                variant="outline"
                size="sm"
                onClick={() => toggleMutation.mutate(u)}
              >
                {u.is_active ? "Disable" : "Enable"}
              </Button>
              <Button
                variant="ghost"
                size="icon"
                onClick={() => deleteMutation.mutate(u.username)}
                aria-label={`Delete ${u.username}`}
              >
                <Trash2 />
              </Button>
            </div>
          );
        },
      },
    ],
    [deleteMutation, toggleMutation]
  );

  const users = usersQuery.data ?? [];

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

      {usersQuery.error && (
        <Alert variant="destructive">
          <AlertTitle>Failed to load users</AlertTitle>
          <AlertDescription>
            {usersQuery.error instanceof Error
              ? usersQuery.error.message
              : "Request failed"}
          </AlertDescription>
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
                <PasswordInput
                  id="new-password"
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
                      <SelectItem value="admin">Admin (Full system)</SelectItem>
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
                  Use <code>*</code> for operators, or e.g. <code>BLDG-01</code>{" "}
                  for a building manager.
                </FieldDescription>
              </Field>
            </FieldGroup>

            <div>
              <Button type="submit" disabled={createMutation.isPending}>
                <Plus data-icon="inline-start" />
                {createMutation.isPending ? "Creating..." : "Create User"}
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
          <DataTable
            columns={columns}
            data={users}
            searchPlaceholder="Filter users..."
            pageSize={10}
          />
        </CardContent>
      </Card>
    </div>
  );
}
