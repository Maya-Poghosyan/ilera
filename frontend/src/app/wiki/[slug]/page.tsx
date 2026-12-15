import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, BookOpen } from "lucide-react";

import { Card, CardContent } from "@/components/ui/card";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { getWikiArticle, WIKI_ARTICLES } from "@/features/wiki/articles";

export function generateStaticParams() {
  return WIKI_ARTICLES.map((article) => ({ slug: article.slug }));
}

export default async function WikiArticlePage({
  params,
}: {
  params: Promise<{ slug: string }>;
}) {
  const { slug } = await params;
  const article = getWikiArticle(slug);
  if (!article) notFound();

  return (
    <main className="flex flex-1 flex-col">
      <SiteHeader />

      <article className="mx-auto w-full max-w-3xl space-y-8 px-6 py-14 pb-24">
        <div className="space-y-4">
          <Link
            href="/wiki"
            className="inline-flex items-center gap-1.5 text-sm font-medium text-muted-foreground hover:text-primary"
          >
            <ArrowLeft className="size-4" aria-hidden="true" />
            All Ilera Wiki guides
          </Link>
          <div className="space-y-2">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-primary/10 px-3 py-1 text-xs font-medium text-primary">
              <BookOpen className="size-3.5" aria-hidden="true" />
              Ilera Wiki
            </span>
            <h1 className="page-title">{article.title}</h1>
            <p className="text-base text-muted-foreground">{article.subtitle}</p>
          </div>
        </div>

        {article.callout && (
          <Card className="border-primary/30 bg-primary/5">
            <CardContent className="space-y-1.5 py-4">
              <p className="text-sm font-semibold text-foreground">{article.callout.title}</p>
              <p className="text-sm text-muted-foreground">{article.callout.body}</p>
            </CardContent>
          </Card>
        )}

        <div className="space-y-7">
          {article.sections.map((section) => (
            <section key={section.heading} className="space-y-3">
              <h2 className="text-xl font-medium">{section.heading}</h2>
              {section.paragraphs.map((p) => (
                <p key={p} className="text-base leading-relaxed text-muted-foreground">
                  {p}
                </p>
              ))}
              {section.bullets && (
                <ul className="list-disc space-y-2 pl-5 text-base leading-relaxed text-muted-foreground">
                  {section.bullets.map((b) => (
                    <li key={b}>{b}</li>
                  ))}
                </ul>
              )}
            </section>
          ))}
        </div>
      </article>

      <SiteFooter />
    </main>
  );
}
