import type { Metadata } from "next";
import { Suspense } from "react";
import { AuthFormSkeleton } from "@/components/auth/auth-form-skeleton";
import { SigninForm } from "@/components/auth/signin-form";

export const metadata: Metadata = { title: "Sign in · MbareTrade AI" };

export default function SigninPage() {
  // useSearchParams (for ?next= and ?reason=) needs a Suspense boundary under cacheComponents.
  return (
    <Suspense fallback={<AuthFormSkeleton fields={2} />}>
      <SigninForm />
    </Suspense>
  );
}
