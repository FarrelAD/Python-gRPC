import { LoginForm } from "@oyivolt/shared/components/login-form";

export function meta() {
  return [{ title: "Sign In | OyiVolt Central" }];
}

export default function CentralLoginPage() {
  return (
    <LoginForm
      title="OyiVolt Central Sign In"
      subtitle="Central Multi-Building Platform — Company Manager and Admin access only."
    />
  );
}
