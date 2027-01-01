import { ProfileView } from "@oyivolt/shared/components/profile-view";
import { RouteErrorView } from "@oyivolt/shared/components/error-state";
import { requireAuth } from "@oyivolt/shared/lib/route-guards";

import type { Route } from "./+types/profile";

export function meta() {
  return [
    { title: "Profile — OyiVolt Central" },
    {
      name: "description",
      content: "Manage your personal OyiVolt Central account and password.",
    },
  ];
}

export async function clientLoader() {
  await requireAuth();
  return null;
}

export default function ProfilePage() {
  return <ProfileView site="central" />;
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  return <RouteErrorView error={error} />;
}
