import { ErrorState } from "@oyivolt/shared/components/error-state";

export function meta() {
  return [{ title: "404 Not Found | OyiVolt Central" }];
}

export default function CentralNotFoundPage() {
  return (
    <ErrorState
      status={404}
      title="Page Not Found"
      description="The central platform route you requested does not exist."
    />
  );
}
