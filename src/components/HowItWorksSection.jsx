import React from 'react';
import {
  FileScan,
  FlaskConical,
  Scale,
  Stethoscope,
  ShieldCheck,
  CheckCircle2,
  Sparkles,
  FileCheck2,
} from 'lucide-react';

const STEPS = [
  {
    step: '01',
    icon: FileScan,
    title: 'Search or Upload Rx',
    description:
      'Type any prescribed brand name or upload a photo of your handwritten or digital prescription.',
    badge: 'OCR + Instant Lookup',
  },
  {
    step: '02',
    icon: FlaskConical,
    title: 'Check the Catalogue Record',
    description:
      "See each brand's generic formulation, dose form, manufacturer and source details from the C-DAC catalogue.",
    badge: 'Catalogue Lookup',
  },
  {
    step: '03',
    icon: Scale,
    title: 'Open the Comparison Group',
    description:
      'Review the four brands linked to the same C-DAC generic formulation record side by side, with manufacturer and source details.',
    badge: 'Catalogue Match',
  },
  {
    step: '04',
    icon: Stethoscope,
    title: 'Confirm with Confidence',
    description:
      'A catalogue match is not a substitution decision. Discuss any change with your doctor or licensed pharmacist.',
    badge: 'Clinical Safety First',
  },
];

const TRUST_PILLARS = [
  {
    icon: ShieldCheck,
    title: 'Transparent Grouping Rule',
    detail:
      'Brands are grouped only when they share one C-DAC Generic Identifier. That is a data-linkage rule, not proof of clinical interchangeability.',
  },
  {
    icon: FileCheck2,
    title: 'Clearly Labelled Data',
    detail:
      'Every record shows its C-DAC identifiers and source. Licence status is UNKNOWN in the source, so nothing is shown as regulator-approved. Categories are heuristic demo labels.',
  },
  {
    icon: Sparkles,
    title: 'No Unsupported Claims',
    detail:
      'The source has no prices, MRP, pack sizes or availability, so none are shown. Clinical text is source metadata, not medical advice.',
  },
];

export default function HowItWorksSection() {
  return (
    <section id="how-it-works" className="bg-canvas py-16 sm:py-24">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        {/* Section Heading */}
        <div className="mx-auto max-w-2xl text-center">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-line bg-subtle px-3.5 py-1 text-xs font-semibold uppercase tracking-wider text-ink-soft">
            How MediMatch Works
          </span>
          <h2 className="mt-4 font-display text-3xl font-extrabold tracking-tight text-ink sm:text-4xl">
            From prescription to clarity in four simple steps
          </h2>
          <p className="mt-3 text-base text-muted sm:text-lg">
            Designed to turn complex pharmacy labels into clear, actionable comparisons for
            patients and caregivers.
          </p>
        </div>

        {/* 4-Step Cards */}
        <div className="relative mt-14 grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
          {/* Desktop Connector Line */}
          <div
            className="pointer-events-none absolute left-[12%] right-[12%] top-12 hidden h-0.5 bg-gradient-to-r from-line via-accent-line to-line lg:block"
            aria-hidden="true"
          />

          {STEPS.map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.step}
                className="group relative flex flex-col rounded-3xl border border-line bg-card p-6 shadow-soft transition-all duration-300 hover:-translate-y-1 hover:border-accent hover:shadow-elevated"
              >
                <div className="flex items-center justify-between">
                  <div className="relative z-10 flex h-12 w-12 items-center justify-center rounded-2xl bg-primary text-primary-icon shadow-sm transition-colors duration-300 group-hover:bg-accent group-hover:text-on-primary">
                    <Icon className="h-6 w-6" />
                  </div>
                  <span className="font-mono text-sm font-bold text-faint transition-colors group-hover:text-accent">
                    STEP {item.step}
                  </span>
                </div>

                <h3 className="mt-5 font-display text-lg font-bold text-ink">
                  {item.title}
                </h3>
                <p className="mt-2 flex-1 text-sm leading-relaxed text-muted">
                  {item.description}
                </p>

                <div className="mt-5 inline-flex w-fit items-center gap-1.5 rounded-full bg-accent-soft px-3 py-1 text-xs font-semibold text-accent-strong">
                  <CheckCircle2 className="h-3.5 w-3.5 text-accent" />
                  <span>{item.badge}</span>
                </div>
              </div>
            );
          })}
        </div>

        {/* Clinical Trust Banner */}
        <div
          id="clinical-trust"
          className="mt-16 overflow-hidden rounded-3xl border border-transparent bg-band p-6 text-white shadow-elevated dark:border-line sm:p-10"
        >
          {/* The trust band is dark in both themes, so it uses fixed light text colours */}
          <div className="grid gap-8 lg:grid-cols-12 lg:items-center">
            <div className="lg:col-span-4">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-teal-500/20 px-3 py-1 text-xs font-semibold text-teal-300">
                <ShieldCheck className="h-3.5 w-3.5" />
                Clinical Integrity
              </span>
              <h3 className="mt-3 font-display text-2xl font-bold leading-snug text-white sm:text-3xl">
                Built around safety and transparency
              </h3>
              <p className="mt-3 text-sm leading-relaxed text-navy-200">
                MediMatch is an information tool, not a substitute for medical advice. It shows
                how medicines compare on their listed composition so you can have an informed
                conversation with your doctor or pharmacist.
              </p>
            </div>

            <div className="grid gap-4 sm:grid-cols-3 lg:col-span-8">
              {TRUST_PILLARS.map((pillar) => {
                const Icon = pillar.icon;
                return (
                  <div
                    key={pillar.title}
                    className="rounded-2xl border border-white/10 bg-white/5 p-5 transition-colors hover:border-teal-400/40 hover:bg-white/10"
                  >
                    <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-teal-500/20 text-teal-300">
                      <Icon className="h-5 w-5" />
                    </div>
                    <h4 className="mt-4 font-display text-base font-bold text-white">
                      {pillar.title}
                    </h4>
                    <p className="mt-1.5 text-xs leading-relaxed text-navy-200">
                      {pillar.detail}
                    </p>
                  </div>
                );
              })}
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
