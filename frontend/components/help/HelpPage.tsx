import Image from "next/image";
import Link from "next/link";
import type { Metadata } from "next";
import { Crosshair, Lightbulb } from "lucide-react";
import { HELP } from "@/lib/help-content";
import { LANGS, LANG_LABEL, type Lang, helpHref } from "@/lib/lang";

export function helpMetadata(lang: Lang): Metadata {
  const c = HELP[lang];
  return {
    title: c.metaTitle,
    description: c.metaDescription,
    alternates: { languages: Object.fromEntries(LANGS.map((l) => [l, helpHref(l)])) },
  };
}

/** Public help page: short explanations with pictures, in Dutch, English or German. No login needed. */
export function HelpPage({ lang }: { lang: Lang }) {
  const c = HELP[lang];
  return (
    <div lang={lang} className="mx-auto max-w-3xl px-4 py-8 sm:py-12">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <Link href="/login" className="flex items-center gap-2 font-bold">
          <Crosshair className="text-blue-600 dark:text-blue-400" size={22} aria-hidden /> LootTracker
        </Link>
        <nav aria-label="Language" className="flex gap-1 text-sm">
          {LANGS.map((l) => (
            <Link key={l} href={helpHref(l)} hrefLang={l} aria-current={l === lang ? "page" : undefined}
              className={`rounded-md px-2.5 py-1 ${l === lang ? "bg-blue-600 text-white" : "text-zinc-600 hover:bg-zinc-100 dark:text-zinc-400 dark:hover:bg-zinc-800"}`}>
              {LANG_LABEL[l]}
            </Link>
          ))}
        </nav>
      </header>

      <h1 className="mt-10 text-3xl font-bold tracking-tight">{c.heading}</h1>
      <p className="mt-3 text-lg leading-relaxed text-zinc-600 dark:text-zinc-400">{c.lead}</p>
      <Link href="/login" className="mt-5 inline-block rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-500">
        {c.toLogin}
      </Link>

      <nav aria-labelledby="help-contents" className="mt-10 rounded-xl border border-zinc-200 bg-white p-5 dark:border-zinc-800 dark:bg-zinc-900">
        <h2 id="help-contents" className="text-sm font-semibold uppercase tracking-wide text-zinc-500">{c.contents}</h2>
        <ul className="mt-3 grid gap-1.5 text-sm sm:grid-cols-2">
          {c.sections.map((s) => (
            <li key={s.id}><a href={`#${s.id}`} className="text-blue-600 hover:underline dark:text-blue-400">{s.title}</a></li>
          ))}
          <li><a href="#faq" className="text-blue-600 hover:underline dark:text-blue-400">{c.faqTitle}</a></li>
        </ul>
      </nav>

      <div className="mt-12 space-y-14">
        {c.sections.map((s) => (
          <section key={s.id} id={s.id} className="scroll-mt-6">
            <h2 className="text-xl font-semibold">{s.title}</h2>
            {s.intro && <p className="mt-2 leading-relaxed text-zinc-700 dark:text-zinc-300">{s.intro}</p>}
            {s.steps && (
              <ol className="mt-4 space-y-2.5">
                {s.steps.map((step, i) => (
                  <li key={i} className="flex gap-3 leading-relaxed">
                    <span className="mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-blue-100 text-xs font-semibold text-blue-700 dark:bg-blue-950 dark:text-blue-300">{i + 1}</span>
                    <span>{step}</span>
                  </li>
                ))}
              </ol>
            )}
            {s.tips?.map((tip, i) => (
              <p key={i} className="mt-4 flex gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:border-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
                <Lightbulb size={16} className="mt-0.5 shrink-0" aria-hidden /> <span>{tip}</span>
              </p>
            ))}
            {s.image && (
              <Image src={s.image.src} alt={s.image.alt} width={1280} height={800} sizes="(max-width: 768px) 100vw, 768px"
                className="mt-5 h-auto w-full rounded-xl border border-zinc-200 shadow-sm dark:border-zinc-800" />
            )}
          </section>
        ))}

        <section id="faq" className="scroll-mt-6">
          <h2 className="text-xl font-semibold">{c.faqTitle}</h2>
          <div className="mt-4 divide-y divide-zinc-200 rounded-xl border border-zinc-200 bg-white dark:divide-zinc-800 dark:border-zinc-800 dark:bg-zinc-900">
            {c.faq.map((f) => (
              <details key={f.q} className="group px-5 py-3">
                <summary className="cursor-pointer font-medium">{f.q}</summary>
                <p className="mt-2 text-sm leading-relaxed text-zinc-600 dark:text-zinc-400">{f.a}</p>
              </details>
            ))}
          </div>
        </section>

        <section className="rounded-xl bg-blue-50 p-5 dark:bg-blue-950/40">
          <h2 className="font-semibold">{c.moreHelpTitle}</h2>
          <p className="mt-1 text-sm text-zinc-700 dark:text-zinc-300">{c.moreHelp}</p>
        </section>
      </div>
    </div>
  );
}
