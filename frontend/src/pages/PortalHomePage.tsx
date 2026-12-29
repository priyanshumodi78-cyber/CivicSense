import { Link } from 'react-router-dom';
import { ArrowRight, MapPin, ShieldCheck, Users, CheckCircle2 } from 'lucide-react';

export function PortalHomePage() {
  return (
    <div className="min-h-screen bg-[#f4f6f9]">
      <header className="border-b border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-4 py-4 sm:px-6 lg:px-8">
          <div className="flex items-center gap-2.5">
            <span className="inline-flex h-9 w-9 items-center justify-center rounded-xl bg-navy-900 text-sm font-bold text-civic-500">
              CS
            </span>
            <span className="text-lg font-bold tracking-tight text-navy-900">
              Civic<span className="text-brand-600">Sense</span>
            </span>
          </div>
          <div className="flex items-center gap-3 text-sm font-medium">
            <Link to="/citizen" className="text-slate-600 transition hover:text-navy-900">
              Citizen Portal
            </Link>
            <Link
              to="/government"
              className="rounded-lg bg-navy-900 px-3.5 py-2 text-white transition hover:bg-navy-800"
            >
              Official Portal
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-6xl px-4 py-14 sm:px-6 lg:px-8">
        <div className="max-w-3xl">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-civic-100 bg-civic-50 px-3 py-1 text-xs font-semibold text-civic-700">
            <MapPin className="h-3.5 w-3.5" />
            Smart Civic Issue Detection &amp; Resolution Platform
          </span>
          <h1 className="mt-5 text-4xl font-bold tracking-tight text-navy-900 sm:text-5xl">
            Two dedicated portals. One accountable civic workflow.
          </h1>
          <p className="mt-4 text-lg leading-relaxed text-slate-600">
            CivicSense connects citizens with local municipal teams through PostGIS-powered
            location routing, transparent tracking, and strict role-based access control.
          </p>
        </div>

        <div className="mt-12 grid gap-6 md:grid-cols-2">
          <div className="flex flex-col rounded-2xl border border-slate-200 bg-white p-8 shadow-sm transition hover:shadow-md">
            <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-brand-50 text-brand-700">
              <Users className="h-6 w-6" />
            </div>
            <h2 className="mt-5 text-2xl font-bold text-navy-900">Citizen Portal</h2>
            <p className="mt-2 text-sm leading-relaxed text-slate-600">
              Report potholes, garbage accumulation, broken streetlights, water leakage, drainage
              problems, and damaged roads with interactive OpenStreetMap pins and photo evidence.
            </p>
            <ul className="mt-5 space-y-2 text-sm text-slate-600">
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-brand-600" />
                Submit &amp; track complaints with live status history
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-brand-600" />
                View assigned authority and responsible department
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-brand-600" />
                Receive real-time in-app progress notifications
              </li>
            </ul>
            <div className="mt-8 flex flex-wrap gap-3 pt-2">
              <Link
                to="/citizen/register"
                className="inline-flex items-center gap-2 rounded-xl bg-brand-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-brand-700"
              >
                Create Citizen Account
                <ArrowRight className="h-4 w-4" />
              </Link>
              <Link
                to="/citizen/login"
                className="inline-flex items-center rounded-xl border border-slate-300 bg-white px-5 py-2.5 text-sm font-semibold text-navy-900 transition hover:bg-slate-50"
              >
                Citizen Sign In
              </Link>
            </div>
          </div>

          <div className="flex flex-col rounded-2xl border border-navy-200 bg-navy-900 p-8 text-white shadow-sm transition hover:shadow-md">
            <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-civic-600 text-white">
              <ShieldCheck className="h-6 w-6" />
            </div>
            <h2 className="mt-5 text-2xl font-bold">Government Official Portal</h2>
            <p className="mt-2 text-sm leading-relaxed text-slate-300">
              Restricted workspace for verified municipal officials, department admins, and
              authority administrators. Accounts are provisioned by authorized administrators only.
            </p>
            <ul className="mt-5 space-y-2 text-sm text-slate-200">
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-civic-500" />
                Authority &amp; department-scoped complaint queue
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-civic-500" />
                Verified status transitions with audit trails
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 text-civic-500" />
                Geographic overview and department management
              </li>
            </ul>
            <div className="mt-8 pt-2">
              <Link
                to="/government/login"
                className="inline-flex items-center gap-2 rounded-xl bg-civic-600 px-5 py-2.5 text-sm font-semibold text-white transition hover:bg-civic-500"
              >
                Official Portal Sign In
                <ArrowRight className="h-4 w-4" />
              </Link>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
