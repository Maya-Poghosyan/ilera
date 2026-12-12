"use client";

import Link from "next/link";
import {
  ClipboardCheck,
  Compass,
  HeartHandshake,
  Scale,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { UncurlingArrow } from "@/components/uncurling-arrow";
import { useAuth } from "@/features/accounts/auth-context";

const features = [
  {
    icon: Compass,
    title: "Eligibility Navigation",
    body: "A short, progressive intake builds a shared CaseProfile and routes your case to the right specialist agents.",
  },
  {
    icon: Scale,
    title: "Determination & Optimization",
    body: "Specialist agents (IHSS, Medi-Cal, PFL, VA…) coordinate over official docs to rank programs and your best strategy.",
  },
  {
    icon: ClipboardCheck,
    title: "Application Completion",
    body: "Agents autofill government PDFs from your profile, ask only what's missing, and stitch everything to download.",
  },
  {
    icon: HeartHandshake,
    title: "Caregiver Support",
    body: "A care calendar, timekeeping & journal, and a document store to keep care organized.",
  },
];

export default function Home() {
  const { user, loading } = useAuth();
  const signedIn = !loading && !!user;
  return (
    <main className="flex flex-1 flex-col">
      <SiteHeader />

      <section className="mx-auto flex max-w-3xl flex-1 flex-col items-center justify-center gap-5 px-6 py-14 text-center sm:py-16">
        <h1 className="text-4xl leading-[1.08] sm:text-5xl">
          Benefits navigation that works for caregivers
        </h1>
        <p className="max-w-xl text-pretty text-base leading-relaxed text-black sm:text-[1.125rem]">
          Unpaid caregivers spend hours navigating fragmented benefits programs. Ilera finds
          what you qualify for, optimizes your strategy, and completes the applications for you.
        </p>
        <Button size="lg" className="h-12 gap-2.5 px-7 text-[1.125rem] hover:pr-9" render={<Link href={signedIn ? "/dashboard" : "/intake"} />}>
          {signedIn ? "Open Dashboard" : "Discover programs"}
          <UncurlingArrow />
        </Button>
      </section>

      <section className="mx-auto grid w-full max-w-5xl grid-cols-1 gap-4 px-6 pb-12 sm:grid-cols-2">
        {features.map((f) => (
          <Card key={f.title} className="gap-1.5 py-3 [--card-spacing:--spacing(4)] sm:py-3.5 sm:[--card-spacing:--spacing(5)] transition-shadow hover:shadow-md">
            <CardHeader className="gap-1">
              <span className="mb-0.5 inline-flex size-9 items-center justify-center rounded-lg bg-accent text-accent-foreground">
                <f.icon className="size-[18px]" />
              </span>
              <CardTitle className="text-[1.375rem] sm:text-[1.5rem]">{f.title}</CardTitle>
            </CardHeader>
            <CardContent className="text-[0.9375rem] leading-snug text-black sm:text-[1rem]">{f.body}</CardContent>
          </Card>
        ))}
      </section>

      <SiteFooter />
    </main>
  );
}
