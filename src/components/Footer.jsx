import React from 'react';
import { ShieldCheck, AlertCircle, ArrowUpRight } from 'lucide-react';
import { DATASET_COPY } from '../lib/dataset';

export default function Footer() {
  return (
    <footer className="border-t border-navy-800 bg-band-deep text-navy-200 dark:border-line">
      <div className="mx-auto max-w-7xl px-4 py-12 sm:px-6 lg:px-8">
        <div className="grid gap-10 md:grid-cols-12">
          {/* Brand Summary */}
          <div className="md:col-span-5">
            <a href="#top" className="inline-flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-navy-900 ring-1 ring-white/15">
                <ShieldCheck className="h-5 w-5 text-teal-400" />
              </div>
              <span className="font-display text-xl font-bold text-white">
                Medi<span className="text-teal-400">Match</span>
              </span>
            </a>
            <p className="mt-3 max-w-sm text-sm leading-relaxed text-navy-300">
              Helping patients and caregivers read prescriptions, check medicine compositions, and
              explore brands with the same active ingredients.
            </p>
          </div>

          {/* Quick Links */}
          <div className="grid grid-cols-2 gap-8 md:col-span-7 sm:grid-cols-3">
            <div>
              <h3 className="text-xs font-bold uppercase tracking-wider text-white">Platform</h3>
              <ul className="mt-3 space-y-2 text-sm">
                <li>
                  <a href="#search-medicines" className="transition-colors hover:text-teal-300">
                    Medicine Search
                  </a>
                </li>
                <li>
                  <a href="#upload-rx" className="transition-colors hover:text-teal-300">
                    Upload Prescription
                  </a>
                </li>
                <li>
                  <a href="#how-it-works" className="transition-colors hover:text-teal-300">
                    How It Works
                  </a>
                </li>
              </ul>
            </div>

            <div>
              <h3 className="text-xs font-bold uppercase tracking-wider text-white">Standards</h3>
              <ul className="mt-3 space-y-2 text-sm">
                <li>
                  <a href="#clinical-trust" className="transition-colors hover:text-teal-300">
                    Matching Rules
                  </a>
                </li>
                <li>
                  <a href="#clinical-trust" className="transition-colors hover:text-teal-300">
                    Data Labels
                  </a>
                </li>
                <li>
                  <a href="#clinical-trust" className="transition-colors hover:text-teal-300">
                    Safety
                  </a>
                </li>
              </ul>
            </div>

            <div className="col-span-2 sm:col-span-1">
              <h3 className="text-xs font-bold uppercase tracking-wider text-white">Sample Data</h3>
              <p className="mt-3 text-xs leading-relaxed text-navy-300">
                {DATASET_COPY.footerData}
              </p>
              <a
                href="#search-medicines"
                className="mt-3 inline-flex items-center gap-1 text-xs font-semibold text-teal-400 hover:text-teal-300"
              >
                <span>Try Live Explorer</span>
                <ArrowUpRight className="h-3.5 w-3.5" />
              </a>
            </div>
          </div>
        </div>

        {/* Clinical Disclaimer: compact note, no box */}
        <div role="note" aria-label="Medical disclaimer" className="mt-8 flex items-start gap-2 text-xs leading-relaxed text-navy-300">
          <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-teal-400" aria-hidden="true" />
          <p className="max-w-4xl">
            <strong className="font-semibold text-white">Medical disclaimer:</strong> MediMatch is an
            informational tool using catalogue data. {DATASET_COPY.footerDisclaimerGroup} are not
            necessarily interchangeable, and OCR can misread prescriptions. It does not
            provide medical advice. Always consult a qualified doctor or pharmacist before
            changing your prescribed medicine, brand or dose.
          </p>
        </div>

        <div className="mt-8 flex flex-col items-center justify-between gap-3 border-t border-white/10 pt-6 text-xs text-navy-400 sm:flex-row">
          <p>© {new Date().getFullYear()} MediMatch</p>
          <p>OCR by Tesseract.js · Runs in your browser</p>
        </div>
      </div>
    </footer>
  );
}
