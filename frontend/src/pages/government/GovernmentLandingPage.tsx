import { Link } from 'react-router-dom';
import { ArrowRight, Building2, LockKeyhole, ShieldCheck } from 'lucide-react';

export function GovernmentLandingPage() {
  return (
    <div className="min-h-screen bg-navy-950 text-white">
      <header className="border-b border-white/10">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 sm:px-6 lg:px-8">
          <Link to="/" className="flex items-center gap-2.5">
            <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-civic-600 text-sm font-bold text-white">
              CS
            </span>
            <span className="text-lg font-bold tracking-tight">
              CivicSense <span className="text-civic-500">Official</span>
            </span>
          </Link>
          <Link
            to="/government/login"
            className="rounded-lg bg-civic-600 px-4 py-2 text-sm font-semibold text-white transition hover:bg-civic-500"
          >
            Official Sign In
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-16 sm:px-6 lg:px-8">
        <div className="max-w-3xl">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-civic-500/40 bg-civic-600/20 px-3 py-1 text-xs font-semibold text-civic-100">
            <LockKeyhole className="h-3.5 w-3.5" />
            Authorized Personnel Only
          </span>
          <h1 className="mt-5 text-4xl font-bold tracking-tight sm:text-5xl">
            Government Official Operations Portal
          </h1>
          <p className="mt-4 text-lg leading-relaxed text-slate-300">
            Manage complaints routed to your verified authority and department, record transparent
            verification and resolution milestones, and coordinate field assignments.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <Link
              to="/government/login"
              className="inline-flex items-center gap-2 rounded-xl bg-civic-600 px-6 py-3 text-sm font-semibold text-white transition hover:bg-civic-500"
            >
              Sign in to Official Workspace
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              to="/"
              className="inline-flex items-center rounded-xl border border-white/20 px-5 py-3 text-sm font-semibold text-slate-200 transition hover:bg-white/10"
            >
              Back to Portal Selection
            </Link>
          </div>
        </div>

        <div className="mt-14 grid gap-5 md:grid-cols-3">
          {[
            {
              icon: <ShieldCheck className="h-5 w-5" />,
              title: 'No Public Registration',
              desc: 'Official accounts are provisioned and verified exclusively by authorized administrators.',
            },
            {
              icon: <Building2 className="h-5 w-5" />,
              title: 'Authority-Scoped Access',
              desc: 'Officials view and update only complaints assigned within their verified authority and department.',
            },
            {
              icon: <LockKeyhole className="h-5 w-5" />,
              title: 'Audited Status Workflow',
              desc: 'Every verification, progress update, resolution, or rejection is recorded with timestamps and actor IDs.',
            },
          ].map((item) => (
            <div key={item.title} className="rounded-2xl border border-white/10 bg-navy-900 p-6">
              <div className="inline-flex rounded-xl bg-civic-600/20 p-2.5 text-civic-500">
                {item.icon}
              </div>
              <h2 className="mt-4 text-base font-semibold">{item.title}</h2>
              <p className="mt-1.5 text-sm text-slate-300">{item.desc}</p>
            </div>
          ))}
        </div>
      </main>
    </div>
  );
}
