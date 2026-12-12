"use client";

import Link from "next/link";
import { Suspense, useState } from "react";
import { useSearchParams } from "next/navigation";
import { CheckCircle, XCircle } from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { SiteHeader } from "@/components/site-header";

function ResetPasswordContent() {
  const searchParams = useSearchParams();
  const token = searchParams.get("token")?.trim() ?? "";

  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [done, setDone] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    if (password.length < 6) {
      setError("Password must be at least 6 characters");
      return;
    }
    if (password !== confirm) {
      setError("Passwords do not match");
      return;
    }
    setSubmitting(true);
    try {
      const res = await fetch("/api/auth/reset-password", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ token, password }),
      });
      if (!res.ok) {
        const body = await res.json().catch(() => null);
        throw new Error(body?.detail ?? "Invalid or expired password reset link.");
      }
      setDone(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not reset password.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <main className="flex flex-1 flex-col">
      <SiteHeader actions={null} />
      <section className="mx-auto flex w-full max-w-2xl flex-1 flex-col items-center justify-center gap-8 px-6 py-16">
        <Card className="w-full">
          {!token ? (
            <div className="text-center">
              <CardHeader>
                <div className="mx-auto mb-3 flex size-12 items-center justify-center rounded-full bg-destructive/10">
                  <XCircle className="size-6 text-destructive" />
                </div>
                <h1 className="page-title">Reset link missing</h1>
              </CardHeader>
              <CardContent className="space-y-4">
                <p className="text-sm text-muted-foreground">
                  This password reset link is incomplete or expired. Request a new link to continue.
                </p>
                <Button render={<Link href="/forgot-password" />}>Request a new link</Button>
              </CardContent>
            </div>
          ) : done ? (
            <div className="text-center">
              <CardHeader>
                <div className="mx-auto mb-3 flex size-12 items-center justify-center rounded-full bg-green-100">
                  <CheckCircle className="size-6 text-green-600" />
                </div>
                <h1 className="page-title">Password updated</h1>
              </CardHeader>
              <CardContent className="space-y-4">
                <p className="text-sm text-muted-foreground">
                  Your password has been reset. You can now sign in with your new password.
                </p>
                <Button className="w-full" render={<Link href="/login" />}>Sign in</Button>
              </CardContent>
            </div>
          ) : (
            <>
              <CardHeader className="text-center">
                <h1 className="page-title">Choose a new password</h1>
                <p className="text-sm text-muted-foreground">
                  Enter a new password for your Ilera account.
                </p>
              </CardHeader>
              <CardContent>
                <form onSubmit={handleSubmit} className="space-y-4">
                  {error && (
                    <div role="alert" className="rounded-md bg-destructive/10 px-3 py-2 text-sm text-destructive">
                      {error}{" "}
                      <Link href="/forgot-password" className="underline">
                        Request a new reset link
                      </Link>
                    </div>
                  )}
                  <div className="space-y-1">
                    <Label htmlFor="new-password">New password</Label>
                    <Input
                      id="new-password"
                      type="password"
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="At least 6 characters"
                      minLength={6}
                      required
                      autoFocus
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="confirm-password">Confirm password</Label>
                    <Input
                      id="confirm-password"
                      type="password"
                      value={confirm}
                      onChange={(e) => setConfirm(e.target.value)}
                      placeholder="Re-enter your password"
                      minLength={6}
                      required
                    />
                  </div>
                  <Button className="w-full" type="submit" disabled={submitting}>
                    {submitting ? "Updating…" : "Update password"}
                  </Button>
                </form>
              </CardContent>
            </>
          )}
        </Card>
      </section>
    </main>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense>
      <ResetPasswordContent />
    </Suspense>
  );
}
