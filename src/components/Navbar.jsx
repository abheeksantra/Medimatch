import React, { useState, useEffect } from 'react';
import { Menu, X, Upload, Search, ShieldCheck, ArrowRight } from 'lucide-react';

export default function Navbar({ onNavigate }) {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    const handleScroll = () => setScrolled(window.scrollY > 12);
    window.addEventListener('scroll', handleScroll, { passive: true });
    return () => window.removeEventListener('scroll', handleScroll);
  }, []);

  // Close the mobile menu with the Escape key
  useEffect(() => {
    if (!mobileOpen) return undefined;
    const onKey = (e) => e.key === 'Escape' && setMobileOpen(false);
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [mobileOpen]);

  const navLinks = [
    { label: 'Find Medicines', href: '#search-medicines' },
    { label: 'Upload Rx', href: '#upload-rx' },
    { label: 'How It Works', href: '#how-it-works' },
    { label: 'Clinical Trust', href: '#clinical-trust' },
  ];

  const handleLinkClick = (href) => {
    setMobileOpen(false);
    if (onNavigate) onNavigate(href);
  };

  return (
    <header
      className={`sticky top-0 z-50 transition-all duration-300 ${
        scrolled
          ? 'glass-nav border-b border-navy-100/80 shadow-soft'
          : 'bg-white/95 border-b border-transparent'
      }`}
    >
      <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3.5 sm:px-6 lg:px-8">
        {/* Brand Logo */}
        <a
          href="#top"
          className="group flex items-center gap-2.5 focus:outline-none"
          aria-label="MediMatch Home"
        >
          <div className="relative flex h-10 w-10 items-center justify-center rounded-xl bg-navy-900 text-white shadow-sm transition-transform duration-300 group-hover:scale-105">
            <ShieldCheck className="h-5 w-5 text-teal-400" />
            <span className="absolute -bottom-0.5 -right-0.5 h-3 w-3 rounded-full border-2 border-white bg-teal-500" />
          </div>
          <div className="flex flex-col">
            <span className="font-display text-xl font-bold tracking-tight text-navy-900">
              Medi<span className="text-teal-600">Match</span>
            </span>
            <span className="hidden text-[10px] font-medium uppercase tracking-widest text-navy-400 sm:block">
              Clinical Rx Intelligence
            </span>
          </div>
        </a>

        {/* Desktop Nav Links */}
        <nav className="hidden items-center gap-1 md:flex" aria-label="Primary Navigation">
          {navLinks.map((item) => (
            <a
              key={item.href}
              href={item.href}
              onClick={() => handleLinkClick(item.href)}
              className="rounded-lg px-3.5 py-2 text-sm font-medium text-navy-600 transition-colors hover:bg-navy-50 hover:text-navy-900"
            >
              {item.label}
            </a>
          ))}
        </nav>

        {/* Desktop Actions */}
        <div className="hidden items-center gap-3 md:flex">
          <a
            href="#search-medicines"
            className="inline-flex items-center gap-1.5 rounded-xl border border-navy-200 bg-white px-3.5 py-2 text-sm font-semibold text-navy-800 transition-all hover:border-teal-500 hover:text-teal-700"
          >
            <Search className="h-4 w-4 text-teal-600" />
            <span>Search</span>
          </a>
          <a
            href="#upload-rx"
            className="inline-flex items-center gap-2 rounded-xl bg-navy-900 px-4 py-2 text-sm font-semibold text-white shadow-sm transition-all hover:-translate-y-0.5 hover:bg-navy-800 hover:shadow-md"
          >
            <Upload className="h-4 w-4 text-teal-400" />
            <span>Upload Prescription</span>
          </a>
        </div>

        {/* Mobile Menu Button */}
        <button
          type="button"
          onClick={() => setMobileOpen((prev) => !prev)}
          className="inline-flex items-center justify-center rounded-xl border border-navy-100 p-2 text-navy-700 transition-colors hover:bg-navy-50 md:hidden"
          aria-expanded={mobileOpen}
          aria-label="Toggle navigation menu"
        >
          {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
        </button>
      </div>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="border-t border-navy-100 bg-white px-4 pb-5 pt-3 shadow-elevated md:hidden">
          <div className="flex flex-col space-y-1">
            {navLinks.map((item) => (
              <a
                key={item.href}
                href={item.href}
                onClick={() => handleLinkClick(item.href)}
                className="flex items-center justify-between rounded-xl px-3.5 py-2.5 text-sm font-medium text-navy-700 transition-colors hover:bg-teal-50 hover:text-teal-800"
              >
                <span>{item.label}</span>
                <ArrowRight className="h-4 w-4 text-navy-300" />
              </a>
            ))}
          </div>
          <div className="mt-4 grid grid-cols-2 gap-2.5 border-t border-navy-100 pt-4">
            <a
              href="#search-medicines"
              onClick={() => handleLinkClick('#search-medicines')}
              className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-navy-200 px-3 py-2.5 text-sm font-semibold text-navy-800"
            >
              <Search className="h-4 w-4 text-teal-600" />
              <span>Search</span>
            </a>
            <a
              href="#upload-rx"
              onClick={() => handleLinkClick('#upload-rx')}
              className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-navy-900 px-3 py-2.5 text-sm font-semibold text-white"
            >
              <Upload className="h-4 w-4 text-teal-400" />
              <span>Upload Rx</span>
            </a>
          </div>
        </div>
      )}
    </header>
  );
}
