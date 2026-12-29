interface PlaceholderPageProps {
  title: string;
  phase: string;
  description: string;
}

export function PlaceholderPage({ title, phase, description }: PlaceholderPageProps) {
  return (
    <section className="rounded-xl border border-dashed border-slate-300 bg-white p-8 shadow-sm">
      <span className="inline-flex items-center rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
        {phase}
      </span>
      <h1 className="mt-3 text-2xl font-semibold tracking-tight text-slate-900">{title}</h1>
      <p className="mt-2 max-w-2xl text-sm leading-relaxed text-slate-600">{description}</p>
    </section>
  );
}
