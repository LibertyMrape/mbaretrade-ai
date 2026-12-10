import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthFormSkeleton } from "@/components/auth/auth-form-skeleton";
import { SignupForm } from "@/components/auth/signup-form";

export const metadata: Metadata = { title: "Create account · MbareTrade AI" };

export default function SignupPage() {
  return (
    <Suspense fallback={<AuthFormSkeleton fields={4} />}>
      <SignupForm />
    </Suspense>
  );
}
