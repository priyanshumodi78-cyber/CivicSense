import { Link } from 'react-router-dom';

const ISSUE_CATEGORIES = [
  { name: 'Potholes', slug: 'pothole' },
  { name: 'Garbage accumulation', slug: 'garbage_accumulation' },
  { name: 'Broken streetlights', slug: 'broken_streetlight' },
  { name: 'Water leakage', slug: 'water_leakage' },
  { name: 'Damaged roads', slug: 'damaged_road' },
] as const;

export function HomePage() {
  return (
    <div className="space-y-8">
      <section className="rounded-2xl border border-slate-200 bg-white p-8 shadow-sm sm:p-10">
        <span className="inline-flex items-center rounded-full bg-brand-50 px-3 py-1 text-xs font-medium text-brand-700">
          Phase 1 Foundation Ready
        </span>
        <h1 className="mt-4 text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
          Smart Civic Issue Detection &amp; Resolution
        </h1>
        <p className="mt-3 max-w-2xl text-base leading-relaxed text-slate-600">
          CivicSense connects citizens with municipal teams through location-aware reporting,
          transparent complaint tracking, analytics, and future image-based issue classification.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link
            to="/report"
            className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-brand-700"
          >
            Report an Issue
          </Link>
          <Link
            to="/map"
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"
          >
            Explore Issue Map
          </Link>
          <Link
            to="/track"
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"
          >
            Track Complaint
          </Link>
        </div>
      </section>

      <section>
        <h2 className="text-lg font-semibold text-slate-900">Supported Civic Issue Categories</h2>
        <p className="mt-1 text-sm text-slate-600">
          Predefined categories scheduled to be seeded in PostgreSQL during Phase 2.
        </p>
        <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
          {ISSUE_CATEGORIES.map((category) => (
            <div
              key={category.slug}
              className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
            >
              <p className="font-medium text-slate-900">{category.name}</p>
              <p className="mt-1 font-mono text-xs text-slate-500">{category.slug}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
