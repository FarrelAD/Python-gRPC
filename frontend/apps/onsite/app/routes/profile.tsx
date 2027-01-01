import { ProfileView } from "@oyivolt/shared/components/profile-view";
import { RouteErrorView } from "@oyivolt/shared/components/error-state";
import { requireAuth } from "@oyivolt/shared/lib/route-guards";

import type { Route } from "./+types/profile";

export function meta() {
  return [
    { title: "Profile — OyiVolt On-Site" },
    {
      name: "description",
      content: "Manage your personal OyiVolt On-Site account.",
    },
  ];
}

export async function clientLoader() {
  await requireAuth();
  return null;
}

export default function ProfilePage() {
  return <ProfileView site="place1" />;
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  return <RouteErrorView error={error} />;
}
