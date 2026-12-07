import React, { useState, useEffect } from 'react';
import { Menu, X, Upload, Search, ShieldCheck, ArrowRight } from 'lucide-react';
import ThemeToggle from './ThemeToggle';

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
          ? 'glass-nav border-b border-line/80 shadow-soft'
          : 'bg-card/95 border-b border-transparent'
      }`}
    >
      <div className="mx-auto flex max-w-7xl items-center justify-between px-4 py-3.5 sm:px-6 lg:px-8">
        {/* Brand Logo */}
        <a
          href="#top"
          className="group flex items-center gap-2.5 focus:outline-none"
          aria-label="MediMatch Home"
        >
          <div className="relative flex h-10 w-10 items-center justify-center rounded-xl bg-primary text-on-primary shadow-sm transition-transform duration-300 group-hover:scale-105">
            <ShieldCheck className="h-5 w-5 text-primary-icon" />
            <span className="absolute -bottom-0.5 -right-0.5 h-3 w-3 rounded-full border-2 border-card bg-accent" />
          </div>
          <div className="flex flex-col">
            <span className="font-display text-xl font-bold tracking-tight text-ink">
              Medi<span className="text-accent">Match</span>
            </span>
            <span className="hidden text-[10px] font-medium uppercase tracking-widest text-faint sm:block">
              Clinical Rx Intelligence
            </span>
          </div>
        </a>

        {/* Desktop Nav Links */}
        <nav className="hidden items-center gap-1 lg:flex" aria-label="Primary Navigation">
          {navLinks.map((item) => (
            <a
              key={item.href}
              href={item.href}
              onClick={() => handleLinkClick(item.href)}
              className="rounded-lg px-3.5 py-2 text-sm font-medium text-muted transition-colors hover:bg-subtle hover:text-ink"
            >
              {item.label}
            </a>
          ))}
        </nav>

        {/* Desktop Actions */}
        <div className="hidden items-center gap-3 lg:flex">
          <ThemeToggle />
          <a
            href="#search-medicines"
            className="inline-flex items-center gap-1.5 rounded-xl border border-line-strong bg-card px-3.5 py-2 text-sm font-semibold text-ink-soft transition-all hover:border-accent hover:text-accent-strong"
          >
            <Search className="h-4 w-4 text-accent" />
            <span>Search</span>
          </a>
          <a
            href="#upload-rx"
            className="inline-flex items-center gap-2 rounded-xl bg-primary px-4 py-2 text-sm font-semibold text-on-primary shadow-sm transition-all hover:-translate-y-0.5 hover:bg-primary-hover hover:shadow-md"
          >
            <Upload className="h-4 w-4 text-primary-icon" />
            <span>Upload Prescription</span>
          </a>
        </div>

        {/* Mobile / tablet: theme toggle + menu button */}
        <div className="flex items-center gap-2 lg:hidden">
          <ThemeToggle />
          <button
            type="button"
            onClick={() => setMobileOpen((prev) => !prev)}
            className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-line bg-card text-ink-soft transition-colors hover:bg-subtle"
            aria-expanded={mobileOpen}
            aria-controls="mobile-nav"
            aria-label="Toggle navigation menu"
          >
            {mobileOpen ? <X className="h-5 w-5" /> : <Menu className="h-5 w-5" />}
          </button>
        </div>
      </div>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div id="mobile-nav" className="border-t border-line bg-card px-4 pb-5 pt-3 shadow-elevated lg:hidden">
          <div className="flex flex-col space-y-1">
            {navLinks.map((item) => (
              <a
                key={item.href}
                href={item.href}
                onClick={() => handleLinkClick(item.href)}
                className="flex items-center justify-between rounded-xl px-3.5 py-2.5 text-sm font-medium text-ink-soft transition-colors hover:bg-accent-soft hover:text-accent-strong"
              >
                <span>{item.label}</span>
                <ArrowRight className="h-4 w-4 text-faint" />
              </a>
            ))}
          </div>
          <div className="mt-4 grid grid-cols-2 gap-2.5 border-t border-line pt-4">
            <a
              href="#search-medicines"
              onClick={() => handleLinkClick('#search-medicines')}
              className="inline-flex items-center justify-center gap-1.5 rounded-xl border border-line-strong px-3 py-2.5 text-sm font-semibold text-ink-soft"
            >
              <Search className="h-4 w-4 text-accent" />
              <span>Search</span>
            </a>
            <a
              href="#upload-rx"
              onClick={() => handleLinkClick('#upload-rx')}
              className="inline-flex items-center justify-center gap-1.5 rounded-xl bg-primary px-3 py-2.5 text-sm font-semibold text-on-primary"
            >
              <Upload className="h-4 w-4 text-primary-icon" />
              <span>Upload Rx</span>
            </a>
          </div>
        </div>
      )}
    </header>
  );
}
