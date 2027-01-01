import { ErrorState } from "@oyivolt/shared/components/error-state";

export function meta() {
  return [{ title: "404 Not Found | OyiVolt On-Site" }];
}

export default function OnsiteNotFoundPage() {
  return (
    <ErrorState
      status={404}
      title="Page Not Found"
      description="The on-site route you requested does not exist."
    />
  );
}
