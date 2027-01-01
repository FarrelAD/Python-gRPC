import { LoginForm } from "@oyivolt/shared/components/login-form";

export function meta() {
  return [{ title: "Sign In | OyiVolt Site" }];
}

export default function OnsiteLoginPage() {
  return (
    <LoginForm
      title="OyiVolt Site Sign In"
      subtitle="Site Local Building Portal — Sign in with your Building Manager, Operator, or Admin account."
    />
  );
}
