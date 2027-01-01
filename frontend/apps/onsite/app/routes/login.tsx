import { LoginForm } from "@oyivolt/shared/components/login-form";

export function meta() {
  return [{ title: "Sign In | OyiVolt On-Site" }];
}

export default function OnsiteLoginPage() {
  return (
    <LoginForm
      title="OyiVolt On-Site Sign In"
      subtitle="Place 1 Local Building Portal — Sign in with your Building Manager, Operator, or Admin account."
    />
  );
}
