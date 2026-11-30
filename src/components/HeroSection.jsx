import React, { useState } from 'react';
import {
  Search,
  Upload,
  CheckCircle2,
  Sparkles,
  ArrowRight,
  FlaskConical,
  ShieldCheck,
  TrendingDown,
  Pill,
} from 'lucide-react';

export default function HeroSection({ onHeroSearch, onGoToUpload }) {
  const [quickQuery, setQuickQuery] = useState('');

  const handleSubmit = (e) => {
    e.preventDefault();
    onHeroSearch(quickQuery.trim() || 'Lipitor 20mg');
  };

  return (
    <section
      id="top"
      className="relative overflow-hidden bg-gradient-to-b from-white via-teal-50/35 to-white pb-16 pt-10 sm:pb-24 sm:pt-16"
    >
      {/* Subtle Background Grid & Ambient Radial Glow */}
      <div className="bg-clinical-grid pointer-events-none absolute inset-0 opacity-70" />
      <div
        className="pointer-events-none absolute -right-32 -top-24 h-96 w-96 rounded-full bg-teal-200/25 blur-3xl"
        aria-hidden="true"
      />
      <div
        className="pointer-events-none absolute -left-24 top-40 h-80 w-80 rounded-full bg-navy-200/20 blur-3xl"
        aria-hidden="true"
      />

      <div className="relative mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="grid items-center gap-12 lg:grid-cols-12 lg:gap-10">
          {/* Left Column: Core Copy & Hero Actions */}
          <div className="animate-fade-up lg:col-span-7">
            <div className="inline-flex items-center gap-2 rounded-full border border-teal-200 bg-teal-50/90 px-3.5 py-1.5 text-xs font-semibold text-teal-800 shadow-sm">
              <Sparkles className="h-3.5 w-3.5 text-teal-600" />
              <span>Active Ingredient Intelligence • Verified Bioequivalence</span>
            </div>

            <h1 className="mt-5 font-display text-4xl font-extrabold leading-[1.1] tracking-tight text-navy-900 sm:text-5xl lg:text-[3.4rem]">
              Find the right medicine.{' '}
              <span className="bg-gradient-to-r from-navy-900 via-teal-700 to-teal-500 bg-clip-text text-transparent">
                Compare with confidence.
              </span>
            </h1>

            <p className="mt-5 max-w-2xl text-base leading-relaxed text-navy-600 sm:text-lg">
              Decode handwritten or digital prescriptions in seconds, verify exact active
              ingredients and strengths, and discover clinically equivalent alternative brands at
              transparent prices.
            </p>

            {/* Quick Hero Search Bar */}
            <form
              onSubmit={handleSubmit}
              className="mt-8 flex flex-col gap-2.5 rounded-2xl border border-navy-100 bg-white p-2 shadow-elevated sm:flex-row sm:items-center"
            >
              <div className="relative flex flex-1 items-center">
                <Search className="ml-3 h-5 w-5 shrink-0 text-teal-600" />
                <input
                  type="text"
                  value={quickQuery}
                  onChange={(e) => setQuickQuery(e.target.value)}
                  placeholder="Search brand or active salt (e.g., Lipitor, Metformin, Augmentin)..."
                  className="w-full bg-transparent px-3 py-2.5 text-sm text-navy-900 placeholder:text-navy-400 focus:outline-none sm:text-base"
                  aria-label="Quick search medicine or active ingredient"
                />
              </div>
              <button
                type="submit"
                className="inline-flex items-center justify-center gap-2 rounded-xl bg-navy-900 px-5 py-3 text-sm font-semibold text-white transition-all hover:bg-navy-800 focus:outline-none focus:ring-2 focus:ring-teal-500 focus:ring-offset-2"
              >
                <span>Compare Brands</span>
                <ArrowRight className="h-4 w-4 text-teal-400" />
              </button>
            </form>

            {/* Secondary Action + Quick Pills */}
            <div className="mt-5 flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={onGoToUpload}
                className="inline-flex items-center gap-2 rounded-xl border border-teal-200 bg-teal-50/70 px-4 py-2.5 text-sm font-semibold text-teal-800 transition-all hover:border-teal-400 hover:bg-teal-100/70"
              >
                <Upload className="h-4 w-4 text-teal-600" />
                <span>Scan or Upload Prescription</span>
              </button>

              <div className="flex flex-wrap items-center gap-1.5 text-xs text-navy-500">
                <span className="font-medium text-navy-400">Popular:</span>
                {['Lipitor 20mg', 'Augmentin 625', 'Nexium 40mg'].map((term) => (
                  <button
                    key={term}
                    type="button"
                    onClick={() => onHeroSearch(term)}
                    className="rounded-lg border border-navy-100 bg-white px-2.5 py-1 font-medium text-navy-700 transition-colors hover:border-teal-300 hover:bg-teal-50 hover:text-teal-800"
                  >
                    {term}
                  </button>
                ))}
              </div>
            </div>

            {/* Trust Stats */}
            <div className="mt-10 grid grid-cols-3 gap-4 border-t border-navy-100/80 pt-7 sm:gap-6">
              <div>
                <div className="font-display text-2xl font-bold text-navy-900 sm:text-3xl">
                  100<span className="text-teal-600">%</span>
                </div>
                <p className="mt-0.5 text-xs font-medium text-navy-500 sm:text-sm">
                  Exact Active Salt Match
                </p>
              </div>
              <div>
                <div className="font-display text-2xl font-bold text-navy-900 sm:text-3xl">
                  Up to 76<span className="text-teal-600">%</span>
                </div>
                <p className="mt-0.5 text-xs font-medium text-navy-500 sm:text-sm">
                  Generic Brand Savings
                </p>
              </div>
              <div>
                <div className="font-display text-2xl font-bold text-navy-900 sm:text-3xl">
                  4-Step
                </div>
                <p className="mt-0.5 text-xs font-medium text-navy-500 sm:text-sm">
                  Rx Clarity & Comparison
                </p>
              </div>
            </div>
          </div>

          {/* Right Column: Interactive-Look Clinical Match Preview Card */}
          <div className="lg:col-span-5">
            <div className="relative mx-auto max-w-md lg:max-w-none">
              {/* Main Elevated Card */}
              <div className="rounded-3xl border border-navy-100 bg-white p-5 shadow-elevated sm:p-6">
                <div className="flex items-center justify-between border-b border-navy-100 pb-4">
                  <div className="flex items-center gap-2.5">
                    <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-50 text-teal-600">
                      <FlaskConical className="h-5 w-5" />
                    </div>
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wider text-teal-700">
                        Active Salt Detected
                      </p>
                      <h2 className="font-display text-base font-bold text-navy-900">
                        Atorvastatin Calcium • 20 mg
                      </h2>
                    </div>
                  </div>
                  <span className="inline-flex items-center gap-1 rounded-full bg-teal-50 px-2.5 py-1 text-xs font-semibold text-teal-700">
                    <CheckCircle2 className="h-3.5 w-3.5" />
                    Verified
                  </span>
                </div>

                {/* Originator Reference Row */}
                <div className="mt-4 rounded-2xl border border-navy-100 bg-navy-50/60 p-3.5">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2.5">
                      <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-navy-900 text-white">
                        <Pill className="h-4 w-4 text-teal-300" />
                      </div>
                      <div>
                        <p className="text-sm font-bold text-navy-900">Lipitor 20mg</p>
                        <p className="text-xs text-navy-500">Originator • Pfizer Labs • 30 tabs</p>
                      </div>
                    </div>
                    <div className="text-right">
                      <p className="font-mono text-sm font-semibold text-navy-900">$42.50</p>
                      <p className="text-[11px] font-medium text-navy-400">Reference</p>
                    </div>
                  </div>
                </div>

                {/* Matched Alternative Brands */}
                <div className="mt-4 space-y-2.5">
                  <div className="flex items-center justify-between px-1 text-xs font-semibold uppercase tracking-wider text-navy-400">
                    <span>Bioequivalent Alternatives</span>
                    <span>Savings</span>
                  </div>

                  <div className="group flex items-center justify-between rounded-2xl border border-teal-200 bg-teal-50/40 p-3.5 transition-all hover:border-teal-400 hover:bg-teal-50/70">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-bold text-navy-900">AtorvaCare 20</span>
                        <span className="rounded-md bg-teal-600 px-1.5 py-0.5 text-[10px] font-bold text-white">
                          99.4% AUC
                        </span>
                      </div>
                      <p className="mt-0.5 text-xs text-navy-600">
                        Teva Pharma • FDA / WHO-GMP
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="font-mono text-sm font-bold text-navy-900">$14.20</p>
                      <span className="inline-flex items-center gap-0.5 text-xs font-bold text-teal-700">
                        <TrendingDown className="h-3 w-3" />
                        Save 67%
                      </span>
                    </div>
                  </div>

                  <div className="flex items-center justify-between rounded-2xl border border-navy-100 bg-white p-3.5 transition-all hover:border-teal-300">
                    <div>
                      <div className="flex items-center gap-2">
                        <span className="text-sm font-bold text-navy-900">LipiNorm 20</span>
                        <span className="rounded-md bg-navy-100 px-1.5 py-0.5 text-[10px] font-semibold text-navy-700">
                          98.9% AUC
                        </span>
                      </div>
                      <p className="mt-0.5 text-xs text-navy-500">
                        Cipla Clinical • USFDA / GMP
                      </p>
                    </div>
                    <div className="text-right">
                      <p className="font-mono text-sm font-bold text-navy-900">$11.90</p>
                      <span className="inline-flex items-center gap-0.5 text-xs font-bold text-teal-700">
                        <TrendingDown className="h-3 w-3" />
                        Save 72%
                      </span>
                    </div>
                  </div>
                </div>

                {/* Card Footer Action */}
                <button
                  type="button"
                  onClick={() => onHeroSearch('Lipitor 20mg')}
                  className="mt-4 flex w-full items-center justify-center gap-2 rounded-xl bg-teal-600 py-2.5 text-sm font-semibold text-white shadow-teal-glow transition-all hover:bg-teal-700"
                >
                  <span>Explore All 4 Matches</span>
                  <ArrowRight className="h-4 w-4" />
                </button>
              </div>

              {/* Floating Micro Badge */}
              <div className="animate-float-slow absolute -bottom-4 -left-3 hidden items-center gap-2.5 rounded-2xl border border-navy-100 bg-white px-4 py-2.5 shadow-elevated sm:flex">
                <div className="flex h-8 w-8 items-center justify-center rounded-full bg-navy-900 text-teal-400">
                  <ShieldCheck className="h-4 w-4" />
                </div>
                <div>
                  <p className="text-xs font-bold text-navy-900">Bioequivalence Checked</p>
                  <p className="text-[11px] text-navy-500">Same strength & dosage form</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
