import React, { useState } from 'react';
import {
  Search,
  Upload,
  CheckCircle2,
  Sparkles,
  ArrowRight,
  FlaskConical,
  ShieldCheck,
  AlertTriangle,
  Pill,
} from 'lucide-react';
import { DATASET_COPY } from '../lib/dataset';

export default function HeroSection({ onHeroSearch, onGoToUpload }) {
  const [quickQuery, setQuickQuery] = useState('');

  const handleSubmit = (e) => {
    e.preventDefault();
    onHeroSearch(quickQuery.trim());
  };

  return (
    <section
      id="top"
      className="relative overflow-hidden bg-gradient-to-b from-canvas via-mint/35 to-canvas pb-16 pt-10 sm:pb-24 sm:pt-16"
    >
      {/* Subtle Background Grid & Ambient Radial Glow */}
      <div className="bg-clinical-grid pointer-events-none absolute inset-0 opacity-70" />
      <div
        className="pointer-events-none absolute -right-32 -top-24 h-96 w-96 rounded-full bg-accent/10 blur-3xl"
        aria-hidden="true"
      />
      <div
        className="pointer-events-none absolute -left-24 top-40 h-80 w-80 rounded-full bg-subtle-strong/20 blur-3xl"
        aria-hidden="true"
      />

      <div className="relative mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        <div className="grid items-center gap-12 lg:grid-cols-12 lg:gap-10">
          {/* Left Column: Core Copy & Hero Actions */}
          <div className="animate-fade-up lg:col-span-7">
            <div className="inline-flex items-center gap-2 rounded-full border border-accent-line bg-accent-soft/90 px-3.5 py-1.5 text-xs font-semibold text-accent-strong shadow-sm">
              <Sparkles className="h-3.5 w-3.5 text-accent" />
              <span>Active Ingredient Lookup • Explainable Matching</span>
            </div>

            <h1 className="mt-5 font-display text-4xl font-extrabold leading-[1.1] tracking-tight text-ink sm:text-5xl lg:text-[3.4rem]">
              Find the right medicine.{' '}
              <span className="bg-gradient-to-r from-ink via-accent-strong to-accent bg-clip-text text-transparent">
                Compare with confidence.
              </span>
            </h1>

            <p className="mt-5 max-w-2xl text-base leading-relaxed text-muted sm:text-lg">
              Read medicine names from a prescription, check each medicine&apos;s composition,
              strength and dosage form, and explore other brands with the same active ingredients
              to discuss with your doctor or pharmacist.
            </p>

            {/* Quick Hero Search Bar */}
            <form
              onSubmit={handleSubmit}
              className="mt-8 flex flex-col gap-2.5 rounded-2xl border border-line bg-card p-2 shadow-elevated sm:flex-row sm:items-center"
            >
              <div className="relative flex flex-1 items-center">
                <Search className="ml-3 h-5 w-5 shrink-0 text-accent" />
                <input
                  type="text"
                  value={quickQuery}
                  onChange={(e) => setQuickQuery(e.target.value)}
                  placeholder={`Search brand, generic or manufacturer (${DATASET_COPY.searchExamples})...`}
                  className="w-full bg-transparent px-3 py-2.5 text-sm text-ink placeholder:text-faint focus:outline-none sm:text-base"
                  aria-label="Quick search medicine or active ingredient"
                />
              </div>
              <button
                type="submit"
                className="inline-flex items-center justify-center gap-2 rounded-xl bg-primary px-5 py-3 text-sm font-semibold text-on-primary transition-all hover:bg-primary-hover focus:outline-none focus:ring-2 focus:ring-accent focus:ring-offset-2 focus:ring-offset-card"
              >
                <span>Compare Brands</span>
                <ArrowRight className="h-4 w-4 text-primary-icon" />
              </button>
            </form>

            {/* Secondary Action + Quick Pills */}
            <div className="mt-5 flex flex-wrap items-center gap-3">
              <button
                type="button"
                onClick={onGoToUpload}
                className="inline-flex items-center gap-2 rounded-xl border border-accent-line bg-accent-soft/70 px-4 py-2.5 text-sm font-semibold text-accent-strong transition-all hover:border-accent hover:bg-accent-soft/70"
              >
                <Upload className="h-4 w-4 text-accent" />
                <span>Scan or Upload Prescription</span>
              </button>

              <div className="flex flex-wrap items-center gap-1.5 text-xs text-muted">
                <span className="font-medium text-faint">Popular:</span>
                {/* Generic ingredients in the C-DAC catalogue (Paracetamol resolves to Acetaminophen via the approved synonym) */}
                {['Paracetamol', 'Telmisartan', 'Pantoprazole'].map((term) => (
                  <button
                    key={term}
                    type="button"
                    onClick={() => onHeroSearch(term)}
                    className="rounded-lg border border-line bg-card px-2.5 py-1 font-medium text-ink-soft transition-colors hover:border-accent hover:bg-accent-soft hover:text-accent-strong"
                  >
                    {term}
                  </button>
                ))}
              </div>
            </div>

            {/* Trust Stats */}
            <div className="mt-10 grid grid-cols-3 gap-4 border-t border-line/80 pt-7 sm:gap-6">
              <div>
                <div className="font-display text-2xl font-bold text-ink sm:text-3xl">
                  3<span className="text-accent">-Rule</span>
                </div>
                <p className="mt-0.5 text-xs font-medium text-muted sm:text-sm">
                  Ingredient, Strength & Form Matching
                </p>
              </div>
              <div>
                <div className="font-display text-2xl font-bold text-ink sm:text-3xl">
                  OCR<span className="text-accent">+</span>
                </div>
                <p className="mt-0.5 text-xs font-medium text-muted sm:text-sm">
                  Editable Prescription Text
                </p>
              </div>
              <div>
                <div className="font-display text-2xl font-bold text-ink sm:text-3xl">
                  4-Step
                </div>
                <p className="mt-0.5 text-xs font-medium text-muted sm:text-sm">
                  Rx Clarity & Comparison
                </p>
              </div>
            </div>
          </div>

          {/* Right Column: Interactive-Look Clinical Match Preview Card */}
          <div className="lg:col-span-5">
            <div className="relative mx-auto max-w-md lg:max-w-none">
              {/* Main Elevated Card */}
              <div className="rounded-3xl border border-line bg-card p-5 shadow-elevated sm:p-6">
                <div className="flex items-center justify-between border-b border-line pb-4">
                  <div className="flex items-center gap-2.5">
                    <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-accent-soft text-accent">
                      <FlaskConical className="h-5 w-5" />
                    </div>
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wider text-accent-strong">
                        Composition
                      </p>
                      <h2 className="font-display text-base font-bold text-ink">
                        Paracetamol • 650 mg • Oral tablet
                      </h2>
                    </div>
                  </div>
                  <span className="inline-flex items-center gap-1 rounded-full border border-warn-line bg-warn-soft px-2.5 py-1 text-xs font-semibold text-warn">
                    Catalogue example
                  </span>
                </div>

                {/* Searched medicine row */}
                <div className="mt-4 rounded-2xl border border-line bg-subtle/60 p-3.5">
                  <div className="flex items-center justify-between">
                    <div className="flex items-center gap-2.5">
                      <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-on-primary">
                        <Pill className="h-4 w-4 text-primary-icon" />
                      </div>
                      <div>
                        <p className="text-sm font-bold text-ink">PCM 650</p>
                        <p className="text-xs text-muted">Intas Pharmaceuticals Limited • Group CG115</p>
                      </div>
                    </div>
                    <div className="text-right">
                      <p className="text-[11px] font-medium text-faint">Searched medicine</p>
                    </div>
                  </div>
                </div>

                {/* Potential alternatives: same-strength brands (CG115), then a
                    different-strength brand from another group (CG116), kept apart */}
                {[
                  {
                    title: 'Potential ingredient-based matches',
                    group: 'Group CG115',
                    // C-DAC comparison group CG115 (Acetaminophen 650 mg oral tablet)
                    rows: [
                      { brand: 'Parafizz 650', maker: 'Cipla Limited', same: true, note: 'Same strength & form' },
                      { brand: 'Welset 650', maker: 'Sun Pharmaceutical Industries Limited', same: true, note: 'Same strength & form' },
                      { brand: 'XTPara 650', maker: 'Torrent Pharmaceuticals Limited', same: true, note: 'Same strength & form' },
                    ],
                  },
                  {
                    title: 'Different strength · not a match',
                    group: 'Group CG116',
                    // C-DAC comparison group CG116 (Acetaminophen 500 mg oral tablet)
                    rows: [
                      { brand: 'Paracip CAPLET 500 mg', maker: 'Cipla Limited • 500 mg oral tablet', same: false, note: 'Different strength' },
                    ],
                  },
                ].map((section) => (
                <div key={section.group} className="mt-4 space-y-2.5">
                  <div className="flex items-center justify-between gap-3 px-1 text-xs font-semibold uppercase tracking-wider text-faint">
                    <span>{section.title}</span>
                    <span className="shrink-0 normal-case tracking-normal">{section.group}</span>
                  </div>

                  {section.rows.map((row) => (
                    <div
                      key={row.brand}
                      className={`flex items-center justify-between gap-3 rounded-2xl border p-3.5 transition-all ${
                        row.same
                          ? 'border-accent-line bg-accent-soft/40 hover:border-accent'
                          : 'border-warn-line bg-warn-soft/40 hover:border-warn-line'
                      }`}
                    >
                      <div>
                        <span className="text-sm font-bold text-ink">{row.brand}</span>
                        <p className="mt-0.5 text-xs text-muted">{row.maker}</p>
                      </div>
                      <span
                        className={`inline-flex shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-bold ${
                          row.same ? 'bg-accent text-on-primary' : 'bg-warn-soft text-warn'
                        }`}
                      >
                        {row.same ? <CheckCircle2 className="h-3 w-3" /> : <AlertTriangle className="h-3 w-3" />}
                        {row.note}
                      </span>
                    </div>
                  ))}
                </div>
                ))}

                {/* Card Footer Action */}
                <button
                  type="button"
                  onClick={() => onHeroSearch('PCM 650')}
                  className="mt-4 flex w-full items-center justify-center gap-2 rounded-xl bg-accent py-2.5 text-sm font-semibold text-on-primary shadow-teal-glow transition-all hover:bg-accent-hover"
                >
                  <span>Explore this example</span>
                  <ArrowRight className="h-4 w-4" />
                </button>
              </div>

              {/* Floating Micro Badge */}
              <div className="animate-float-slow absolute -bottom-4 -left-3 hidden items-center gap-2.5 rounded-2xl border border-line bg-card px-4 py-2.5 shadow-elevated motion-reduce:animate-none sm:flex">
                <div className="flex h-8 w-8 items-center justify-center rounded-full bg-primary text-primary-icon">
                  <ShieldCheck className="h-4 w-4" />
                </div>
                <div>
                  <p className="text-xs font-bold text-ink">Differences highlighted</p>
                  <p className="text-[11px] text-muted">Strength, form & release type</p>
                </div>
              </div>

            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
