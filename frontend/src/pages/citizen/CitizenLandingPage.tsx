import { Link } from 'react-router-dom';
import { ArrowRight, Bell, FilePlus2, MapPin, Shield } from 'lucide-react';

export function CitizenLandingPage() {
  return (
    <div className="min-h-screen bg-[#f4f6f9]">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 sm:px-6 lg:px-8">
          <Link to="/" className="flex items-center gap-2.5">
            <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-navy-900 text-sm font-bold text-civic-500">
              CS
            </span>
            <span className="text-lg font-bold tracking-tight text-navy-900">
              Civic<span className="text-brand-600">Sense</span> Citizen
            </span>
          </Link>
          <div className="flex items-center gap-2.5">
            <Link
              to="/citizen/login"
              className="rounded-lg px-3.5 py-2 text-sm font-medium text-navy-900 transition hover:bg-slate-100"
            >
              Sign in
            </Link>
            <Link
              to="/citizen/register"
              className="rounded-lg bg-brand-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-brand-700"
            >
              Register
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-14 sm:px-6 lg:px-8">
        <div className="rounded-3xl border border-slate-200 bg-white p-8 shadow-sm sm:p-12">
          <span className="inline-flex items-center rounded-full bg-brand-50 px-3 py-1 text-xs font-semibold text-brand-700">
            Citizen Services Portal
          </span>
          <h1 className="mt-4 max-w-2xl text-3xl font-bold tracking-tight text-navy-900 sm:text-4xl">
            Report neighborhood infrastructure issues and track them to resolution.
          </h1>
          <p className="mt-3 max-w-2xl text-base leading-relaxed text-slate-600">
            Pin exact locations on OpenStreetMap, attach photo evidence, and monitor updates as your
            complaint moves through verification, department assignment, and repair.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link
              to="/citizen/register"
              className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-700"
            >
              Get Started
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              to="/citizen/login"
              className="inline-flex items-center rounded-xl border border-slate-300 bg-white px-5 py-2.5 text-sm font-semibold text-navy-900 transition hover:bg-slate-50"
            >
              I already have an account
            </Link>
          </div>
        </div>

        <div className="mt-8 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { icon: <FilePlus2 className="h-5 w-5" />, title: 'Simple Reporting', desc: 'Submit structured reports with category, severity, and photo.' },
            { icon: <MapPin className="h-5 w-5" />, title: 'Exact Location', desc: 'Drop a pin on OpenStreetMap or use browser geolocation.' },
            { icon: <Shield className="h-5 w-5" />, title: 'Verified Routing', desc: 'Automatically routed using PostGIS jurisdiction boundaries.' },
            { icon: <Bell className="h-5 w-5" />, title: 'Status Updates', desc: 'Receive in-app notifications as officials update progress.' },
          ].map((card) => (
            <div key={card.title} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="inline-flex rounded-xl bg-civic-50 p-2.5 text-civic-700">{card.icon}</div>
              <h2 className="mt-3 text-base font-semibold text-navy-900">{card.title}</h2>
              <p className="mt-1 text-sm text-slate-600">{card.desc}</p>
            </div>
          ))}
        </div>
      </main>
    </div>
  );
}
