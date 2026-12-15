import Link from "next/link";
import { ArrowRight, BookOpen } from "lucide-react";

import { Card, CardContent } from "@/components/ui/card";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { WIKI_ARTICLES } from "@/features/wiki/articles";

export default function WikiIndexPage() {
  return (
    <main className="flex flex-1 flex-col">
      <SiteHeader />

      <section className="mx-auto flex max-w-3xl flex-col items-center gap-4 px-6 py-16 text-center">
        <span className="inline-flex items-center gap-1.5 rounded-full bg-primary/10 px-3 py-1 text-xs font-medium text-primary">
          <BookOpen className="size-3.5" aria-hidden="true" />
          Ilera Wiki
        </span>
        <h1 className="page-title">Caregiving &amp; Benefits Guide</h1>
        <p className="max-w-2xl text-pretty text-base text-muted-foreground">
          Plain-English explainers for the roles, forms, and terms you&apos;ll see while applying for California caregiver benefits.
        </p>
      </section>

      <section className="mx-auto grid w-full max-w-3xl grid-cols-1 gap-4 px-6 pb-24">
        {WIKI_ARTICLES.map((article) => (
          <Link key={article.slug} href={`/wiki/${article.slug}`} className="group block">
            <Card className="transition-colors group-hover:border-primary">
              <CardContent className="flex items-start justify-between gap-4 py-5">
                <div className="space-y-1.5">
                  <h2 className="text-lg font-medium group-hover:text-primary">{article.title}</h2>
                  <p className="text-sm text-muted-foreground">{article.summary}</p>
                </div>
                <ArrowRight className="mt-1 size-5 shrink-0 text-muted-foreground transition-transform group-hover:translate-x-0.5 group-hover:text-primary" aria-hidden="true" />
              </CardContent>
            </Card>
          </Link>
        ))}
      </section>

      <SiteFooter />
    </main>
  );
}
