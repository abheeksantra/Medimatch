import React from 'react';
import { ShieldCheck, AlertCircle, ArrowUpRight } from 'lucide-react';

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
                College project demo. Uses a 1,200-brand sample of the C-DAC CDCI catalogue.
                Licence status is unknown in the source, and it contains no prices.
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

        {/* Clinical Disclaimer */}
        <div className="mt-10 flex flex-col gap-3 rounded-2xl border border-white/10 bg-white/5 p-4 text-xs text-navy-300 sm:flex-row sm:items-center">
          <AlertCircle className="h-4 w-4 shrink-0 text-teal-400" />
          <p>
            <strong className="text-white">Medical Disclaimer:</strong> MediMatch is an
            informational tool using catalogue data. Brands that share a C-DAC generic formulation
            record are not necessarily interchangeable, and OCR can misread prescriptions. It does not
            provide medical advice. Always consult a qualified doctor or pharmacist before
            changing your prescribed medicine, brand or dose.
          </p>
        </div>

        <div className="mt-8 flex flex-col items-center justify-between gap-3 border-t border-white/10 pt-6 text-xs text-navy-400 sm:flex-row">
          <p>© {new Date().getFullYear()} MediMatch · College project demo</p>
          <p>OCR by Tesseract.js · Runs in your browser</p>
        </div>
      </div>
    </footer>
  );
}
