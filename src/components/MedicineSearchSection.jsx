import React, { useState, useMemo, useRef, useEffect, useCallback } from 'react';
import {
  Search,
  X,
  FlaskConical,
  Building2,
  ArrowUpDown,
  Check,
  Scale,
  Info,
  Pill,
  AlertTriangle,
  Loader2,
  Database,
  ServerCrash,
} from 'lucide-react';
import { searchMedicines, getAlternatives } from '../services/api';
import { formatPrice, orNotAvailable, sourceLabel, MATCH_LEVELS } from '../lib/format';

const QUICK_SEARCH_CHIPS = ['Dolo 650', 'Augmentin 625', 'Glycomet 500', 'Atorva 10', 'Pan 40'];
const MAX_COMPARE = 3;

function SourceBadge({ medicine }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
        medicine.is_sample
          ? 'border border-amber-200 bg-amber-50 text-amber-800'
          : 'border border-navy-200 bg-navy-50 text-navy-700'
      }`}
    >
      <Database className="h-3 w-3" />
      {sourceLabel(medicine)}
    </span>
  );
}

function MatchBadge({ level }) {
  const info = MATCH_LEVELS[level];
  if (!info) return null;
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-bold ${
        info.tone === 'same' ? 'bg-teal-50 text-teal-800' : 'bg-amber-50 text-amber-800'
      }`}
    >
      {info.tone === 'same' ? <Check className="h-3 w-3" /> : <AlertTriangle className="h-3 w-3" />}
      {info.short}
    </span>
  );
}

export default function MedicineSearchSection({ externalSearch }) {
  const [query, setQuery] = useState('');
  const [suggestions, setSuggestions] = useState([]);
  const [suggestState, setSuggestState] = useState('idle'); // idle | loading | done | error
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [highlighted, setHighlighted] = useState(-1);

  const [selected, setSelected] = useState(null); // { medicine, alternatives, rule }
  const [detailState, setDetailState] = useState('idle'); // idle | loading | done | error
  const [errorMessage, setErrorMessage] = useState('');
  const [notFoundQuery, setNotFoundQuery] = useState('');

  const [typeFilter, setTypeFilter] = useState('all'); // all | same | different
  const [sortBy, setSortBy] = useState('match'); // match | name
  const [compareIds, setCompareIds] = useState([]);

  const searchContainerRef = useRef(null);
  const latestQueryRef = useRef('');

  // ---- Loading a medicine + its alternatives -------------------------------
  const selectMedicine = useCallback(async (medicineId) => {
    setDetailState('loading');
    setErrorMessage('');
    setNotFoundQuery('');
    setCompareIds([]);
    setTypeFilter('all');
    try {
      const data = await getAlternatives(medicineId);
      setSelected(data);
      setQuery(data.medicine.brand_name);
      setDetailState('done');
    } catch (err) {
      setErrorMessage(err.message);
      setDetailState('error');
    }
  }, []);

  // Search and open the best result (used by chips, hero search, Enter key)
  const searchAndSelect = useCallback(
    async (text) => {
      const q = text.trim();
      if (!q) return;
      setQuery(q);
      setDropdownOpen(false);
      setDetailState('loading');
      setErrorMessage('');
      try {
        const data = await searchMedicines(q, { limit: 1 });
        if (data.medicines.length > 0) {
          await selectMedicine(data.medicines[0].id);
        } else {
          setSelected(null);
          setNotFoundQuery(q);
          setDetailState('idle');
        }
      } catch (err) {
        setErrorMessage(err.message);
        setDetailState('error');
      }
    },
    [selectMedicine]
  );

  // ---- External triggers (hero search, prescription "Compare") -------------
  useEffect(() => {
    if (!externalSearch?.nonce) return;
    if (externalSearch.medicineId) {
      selectMedicine(externalSearch.medicineId);
    } else if (externalSearch.query) {
      searchAndSelect(externalSearch.query);
    }
  }, [externalSearch, selectMedicine, searchAndSelect]);

  // ---- Debounced autocomplete --------------------------------------------
  useEffect(() => {
    const q = query.trim();
    latestQueryRef.current = q;
    if (!dropdownOpen || q.length < 2) {
      setSuggestions([]);
      setSuggestState('idle');
      return undefined;
    }
    setSuggestState('loading');
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const data = await searchMedicines(q, { limit: 8, signal: controller.signal });
        if (latestQueryRef.current !== q) return;
        setSuggestions(data.medicines);
        setHighlighted(data.medicines.length ? 0 : -1);
        setSuggestState('done');
      } catch (err) {
        if (err.name === 'AbortError') return;
        setErrorMessage(err.message);
        setSuggestState('error');
      }
    }, 250);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [query, dropdownOpen]);

  // Close dropdown on outside click
  useEffect(() => {
    const handleClickOutside = (e) => {
      if (searchContainerRef.current && !searchContainerRef.current.contains(e.target)) {
        setDropdownOpen(false);
      }
    };
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  const handleSelectSuggestion = (medicine) => {
    setDropdownOpen(false);
    selectMedicine(medicine.id);
  };

  const handleKeyDown = (e) => {
    if (e.key === 'ArrowDown') {
      e.preventDefault();
      setDropdownOpen(true);
      setHighlighted((i) => (suggestions.length ? (i + 1) % suggestions.length : -1));
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      setHighlighted((i) => (suggestions.length ? (i - 1 + suggestions.length) % suggestions.length : -1));
    } else if (e.key === 'Enter') {
      e.preventDefault();
      if (dropdownOpen && highlighted >= 0 && suggestions[highlighted]) {
        handleSelectSuggestion(suggestions[highlighted]);
      } else {
        searchAndSelect(query);
      }
    } else if (e.key === 'Escape') {
      setDropdownOpen(false);
    }
  };

  // ---- Alternatives filtering / comparison -------------------------------
  const alternatives = selected?.alternatives ?? [];
  const sameCount = alternatives.filter((a) => a.match_level === 'same_composition_form').length;

  const displayedAlternatives = useMemo(() => {
    let list = [...alternatives];
    if (typeFilter === 'same') list = list.filter((a) => a.match_level === 'same_composition_form');
    if (typeFilter === 'different') list = list.filter((a) => a.match_level !== 'same_composition_form');
    if (sortBy === 'name') {
      list.sort((a, b) => a.medicine.brand_name.localeCompare(b.medicine.brand_name));
    }
    return list; // backend already orders by closest match
  }, [alternatives, typeFilter, sortBy]);

  const toggleCompare = (id) => {
    setCompareIds((prev) => {
      if (prev.includes(id)) return prev.filter((x) => x !== id);
      if (prev.length >= MAX_COMPARE) return [...prev.slice(1), id];
      return [...prev, id];
    });
  };

  const compareColumns = useMemo(() => {
    if (!selected) return [];
    const chosen = alternatives.filter((a) => compareIds.includes(a.medicine.id));
    return [{ medicine: selected.medicine, match_level: null }, ...chosen];
  }, [selected, alternatives, compareIds]);

  const COMPARE_ROWS = [
    { label: 'Composition', get: (m) => m.composition },
    { label: 'Strength', get: (m) => m.strength },
    { label: 'Dosage form', get: (m) => m.dosage_form },
    { label: 'Release type', get: (m) => m.release_type },
    { label: 'Manufacturer', get: (m) => orNotAvailable(m.manufacturer), plain: true },
    { label: 'Marketer', get: (m) => orNotAvailable(m.marketer), plain: true },
    { label: 'Pack size', get: (m) => orNotAvailable(m.pack_size), plain: true },
    { label: 'MRP', get: (m) => formatPrice(m.mrp), plain: true },
    { label: 'Data source', get: (m) => sourceLabel(m), plain: true },
  ];

  const med = selected?.medicine;
  const listboxId = 'medicine-search-listbox';

  return (
    <section
      id="search-medicines"
      className="border-y border-navy-100/80 bg-navy-50/40 py-16 sm:py-24"
    >
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        {/* Section Header */}
        <div className="mx-auto max-w-2xl text-center">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-teal-200 bg-teal-50 px-3.5 py-1 text-xs font-semibold uppercase tracking-wider text-teal-800">
            <Search className="h-3.5 w-3.5 text-teal-600" />
            Medicine Explorer & Comparison
          </span>
          <h2 className="mt-4 font-display text-3xl font-extrabold tracking-tight text-navy-900 sm:text-4xl">
            Search by brand or active ingredient
          </h2>
          <p className="mt-3 text-base text-navy-600">
            Look up a medicine&apos;s composition, strength and dosage form, then review other
            brands that list the same active ingredients.
          </p>
        </div>

        {/* Search Input & Autocomplete Box */}
        <div ref={searchContainerRef} className="relative mx-auto mt-10 max-w-3xl">
          <div className="flex items-center rounded-2xl border border-navy-200 bg-white px-4 py-2 shadow-elevated transition-all focus-within:border-teal-500 focus-within:ring-4 focus-within:ring-teal-500/10">
            <Search className="h-5 w-5 shrink-0 text-teal-600" aria-hidden="true" />
            <input
              type="text"
              role="combobox"
              aria-expanded={dropdownOpen}
              aria-controls={listboxId}
              aria-autocomplete="list"
              aria-activedescendant={
                dropdownOpen && highlighted >= 0 ? `medicine-option-${highlighted}` : undefined
              }
              value={query}
              onFocus={() => setDropdownOpen(true)}
              onKeyDown={handleKeyDown}
              onChange={(e) => {
                setQuery(e.target.value);
                setDropdownOpen(true);
              }}
              placeholder="Type a brand (e.g., Dolo 650) or ingredient (e.g., Paracetamol)..."
              className="w-full bg-transparent px-3 py-2.5 text-sm text-navy-900 placeholder:text-navy-400 focus:outline-none sm:text-base"
              aria-label="Search medicines by brand name or active ingredient"
            />
            {suggestState === 'loading' && (
              <Loader2 className="h-4 w-4 animate-spin text-navy-400" aria-label="Searching" />
            )}
            {query && (
              <button
                type="button"
                onClick={() => {
                  setQuery('');
                  setDropdownOpen(true);
                }}
                className="rounded-lg p-1.5 text-navy-400 transition-colors hover:bg-navy-50 hover:text-navy-700"
                aria-label="Clear search"
              >
                <X className="h-4 w-4" />
              </button>
            )}
          </div>

          {/* Live Autocomplete Dropdown */}
          {dropdownOpen && query.trim().length >= 2 && suggestState !== 'idle' && (
            <div className="absolute left-0 right-0 z-30 mt-2 overflow-hidden rounded-2xl border border-navy-100 bg-white shadow-elevated">
              <div className="border-b border-navy-100 bg-navy-50/50 px-4 py-2 text-xs font-semibold uppercase tracking-wider text-navy-500">
                {suggestState === 'loading' && 'Searching…'}
                {suggestState === 'error' && 'Search unavailable'}
                {suggestState === 'done' &&
                  (suggestions.length > 0
                    ? `Matching medicines (${suggestions.length})`
                    : 'No match in the current dataset')}
              </div>
              {suggestState === 'error' && (
                <p className="px-4 py-4 text-sm text-navy-600">{errorMessage}</p>
              )}
              {suggestState === 'done' && suggestions.length > 0 && (
                <ul id={listboxId} role="listbox" className="max-h-72 divide-y divide-navy-100/70 overflow-y-auto">
                  {suggestions.map((m, idx) => (
                    <li
                      key={m.id}
                      id={`medicine-option-${idx}`}
                      role="option"
                      aria-selected={idx === highlighted}
                    >
                      <button
                        type="button"
                        onMouseEnter={() => setHighlighted(idx)}
                        onClick={() => handleSelectSuggestion(m)}
                        tabIndex={-1}
                        className={`flex w-full items-center justify-between gap-3 px-4 py-3 text-left transition-colors ${
                          idx === highlighted ? 'bg-teal-50/70' : 'hover:bg-teal-50/60'
                        }`}
                      >
                        <div>
                          <p className="text-sm font-bold text-navy-900">
                            {m.brand_name}{' '}
                            <span className="font-normal text-navy-500">• {m.dosage_form}</span>
                          </p>
                          <p className="mt-0.5 text-xs font-medium text-teal-700">
                            Composition: {m.composition}
                          </p>
                        </div>
                        <span className="shrink-0 text-[11px] font-medium text-navy-400">
                          {orNotAvailable(m.manufacturer)}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              {suggestState === 'done' && suggestions.length === 0 && (
                <p className="px-4 py-5 text-center text-sm text-navy-500">
                  Nothing found for “{query.trim()}”. The demo dataset is small; try one of the
                  sample searches below.
                </p>
              )}
            </div>
          )}

          {/* Quick Sample Chips */}
          <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
            <span className="text-xs font-semibold text-navy-500">Try a sample search:</span>
            {QUICK_SEARCH_CHIPS.map((chip) => {
              const isSelected = med?.brand_name.toLowerCase().startsWith(chip.toLowerCase());
              return (
                <button
                  key={chip}
                  type="button"
                  aria-pressed={Boolean(isSelected)}
                  onClick={() => searchAndSelect(chip)}
                  className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition-all ${
                    isSelected
                      ? 'bg-navy-900 text-white shadow-sm'
                      : 'border border-navy-200 bg-white text-navy-700 hover:border-teal-400 hover:bg-teal-50 hover:text-teal-800'
                  }`}
                >
                  {chip}
                </button>
              );
            })}
          </div>
        </div>

        {/* Error / empty / loading states */}
        {detailState === 'error' && (
          <div
            role="alert"
            className="mx-auto mt-10 flex max-w-3xl items-start gap-3 rounded-2xl border border-red-200 bg-red-50 px-5 py-4 text-sm text-red-800"
          >
            <ServerCrash className="mt-0.5 h-5 w-5 shrink-0" />
            <span>{errorMessage}</span>
          </div>
        )}

        {notFoundQuery && detailState !== 'loading' && (
          <div className="mx-auto mt-10 max-w-3xl rounded-2xl border border-navy-100 bg-white px-5 py-4 text-center text-sm text-navy-600 shadow-soft">
            No medicine matching <strong className="text-navy-900">“{notFoundQuery}”</strong> was
            found in the current dataset.
          </div>
        )}

        {detailState === 'loading' && (
          <div className="mt-10 flex items-center justify-center gap-2 rounded-3xl border border-navy-100 bg-white p-10 text-sm font-medium text-navy-500 shadow-soft">
            <Loader2 className="h-5 w-5 animate-spin text-teal-600" />
            Loading medicine details…
          </div>
        )}

        {detailState !== 'loading' && !med && !notFoundQuery && detailState !== 'error' && (
          <div className="mt-10 rounded-3xl border border-dashed border-navy-200 bg-white/60 p-10 text-center">
            <Pill className="mx-auto h-8 w-8 text-teal-600" />
            <p className="mt-3 font-display text-lg font-bold text-navy-900">
              Search for a medicine to get started
            </p>
            <p className="mt-1 text-sm text-navy-500">
              Its composition, strength and dosage form will appear here, followed by other brands
              with the same active ingredients.
            </p>
          </div>
        )}

        {/* Selected medicine banner */}
        {detailState === 'done' && med && (
          <>
            <div className="mt-10 rounded-3xl border border-navy-100 bg-white p-6 shadow-soft sm:p-7">
              <div className="flex flex-col justify-between gap-6 lg:flex-row">
                <div className="space-y-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="inline-flex items-center gap-1.5 rounded-full bg-teal-50 px-3 py-1 text-xs font-bold text-teal-800">
                      <FlaskConical className="h-3.5 w-3.5 text-teal-600" />
                      {med.composition}
                    </span>
                    <span className="rounded-full bg-navy-100 px-3 py-1 font-mono text-xs font-semibold text-navy-800">
                      {med.strength}
                    </span>
                    <span className="rounded-full border border-navy-100 bg-white px-3 py-1 text-xs font-medium text-navy-600">
                      {med.dosage_form}
                    </span>
                    <SourceBadge medicine={med} />
                  </div>

                  <h3 className="font-display text-2xl font-bold text-navy-900">{med.brand_name}</h3>
                  <p className="flex items-center gap-1.5 text-sm text-navy-600">
                    <Building2 className="h-4 w-4 text-navy-400" />
                    Manufacturer: {orNotAvailable(med.manufacturer)}
                  </p>

                  <dl className="mt-3 grid max-w-3xl grid-cols-2 gap-x-6 gap-y-3 text-sm sm:grid-cols-3">
                    {[
                      ['Release type', med.release_type],
                      ['Marketer', orNotAvailable(med.marketer)],
                      ['Pack size', orNotAvailable(med.pack_size)],
                      ['MRP', formatPrice(med.mrp)],
                      ['Registry ID', orNotAvailable(med.registry_id)],
                      ['Last updated', orNotAvailable(med.last_updated)],
                    ].map(([label, value]) => (
                      <div key={label}>
                        <dt className="text-[11px] font-semibold uppercase tracking-wider text-navy-400">
                          {label}
                        </dt>
                        <dd className="font-medium text-navy-800">{value}</dd>
                      </div>
                    ))}
                  </dl>
                  {med.data_note && (
                    <p className="max-w-3xl pt-1 text-xs text-amber-800">{med.data_note}</p>
                  )}
                </div>

                {/* Matching rule explanation */}
                <div className="flex shrink-0 flex-col gap-2 self-start rounded-2xl border border-navy-100 bg-navy-50/60 p-4 lg:w-80">
                  <span className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-navy-500">
                    <Info className="h-3.5 w-3.5" />
                    How alternatives are found
                  </span>
                  <p className="text-xs leading-relaxed text-navy-600">{selected.rule}</p>
                </div>
              </div>

              {/* Filter & Sort Controls */}
              <div className="mt-6 flex flex-col justify-between gap-3 border-t border-navy-100 pt-5 sm:flex-row sm:items-center">
                <div className="flex flex-wrap items-center gap-2">
                  {[
                    { key: 'all', label: `All alternatives (${alternatives.length})` },
                    { key: 'same', label: `Same strength & form (${sameCount})` },
                    { key: 'different', label: `Different strength / form (${alternatives.length - sameCount})` },
                  ].map((tab) => (
                    <button
                      key={tab.key}
                      type="button"
                      aria-pressed={typeFilter === tab.key}
                      onClick={() => setTypeFilter(tab.key)}
                      className={`rounded-xl px-3.5 py-1.5 text-xs font-semibold transition-all ${
                        typeFilter === tab.key
                          ? 'bg-navy-900 text-white shadow-sm'
                          : 'bg-navy-50 text-navy-600 hover:bg-navy-100'
                      }`}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>

                <div className="flex items-center gap-2">
                  <ArrowUpDown className="h-4 w-4 text-navy-400" aria-hidden="true" />
                  <label htmlFor="sort-alternatives" className="text-xs font-medium text-navy-500">
                    Sort:
                  </label>
                  <select
                    id="sort-alternatives"
                    value={sortBy}
                    onChange={(e) => setSortBy(e.target.value)}
                    className="rounded-xl border border-navy-200 bg-white px-3 py-1.5 text-xs font-semibold text-navy-800 focus:border-teal-500 focus:outline-none"
                  >
                    <option value="match">Closest match first</option>
                    <option value="name">Brand name (A–Z)</option>
                  </select>
                </div>
              </div>
            </div>

            {/* Substitution disclaimer */}
            <div className="mt-6 flex items-start gap-2.5 rounded-2xl border border-amber-200 bg-amber-50/70 px-4 py-3 text-xs leading-relaxed text-amber-900">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
              <span>
                These are <strong>potential ingredient-based matches</strong>, not confirmed
                substitutes. Listing the same active ingredients does not establish clinical
                equivalence. Always consult your doctor or pharmacist before changing a medicine.
              </span>
            </div>

            {/* Alternatives Cards Grid */}
            {displayedAlternatives.length === 0 ? (
              <div className="mt-6 rounded-3xl border border-dashed border-navy-200 bg-white/60 p-8 text-center text-sm text-navy-500">
                {alternatives.length === 0
                  ? 'No other brands with exactly these active ingredients are in the current dataset.'
                  : 'No alternatives in this category. Try “All alternatives”.'}
              </div>
            ) : (
              <div className="mt-6 grid gap-5 md:grid-cols-2 lg:grid-cols-3">
                {displayedAlternatives.map((alt) => {
                  const m = alt.medicine;
                  const isCompared = compareIds.includes(m.id);
                  const rows = [
                    ['Composition', m.composition, m.composition === med.composition],
                    ['Strength', m.strength, m.strength === med.strength],
                    ['Dosage form', m.dosage_form, m.dosage_form === med.dosage_form],
                    ['Release type', m.release_type, m.release_type === med.release_type],
                  ];
                  return (
                    <article
                      key={m.id}
                      className={`group flex flex-col justify-between rounded-3xl border bg-white p-6 shadow-soft transition-all duration-300 hover:-translate-y-1 hover:shadow-elevated motion-reduce:transform-none ${
                        isCompared
                          ? 'border-teal-500 ring-2 ring-teal-500/20'
                          : 'border-navy-100 hover:border-teal-300'
                      }`}
                    >
                      <div>
                        <div className="flex items-start justify-between gap-2">
                          <MatchBadge level={alt.match_level} />
                          <SourceBadge medicine={m} />
                        </div>

                        <div className="mt-4">
                          <h4 className="font-display text-xl font-bold text-navy-900">{m.brand_name}</h4>
                          <div className="mt-1 flex items-center gap-1.5 text-xs font-medium text-navy-500">
                            <Building2 className="h-3.5 w-3.5 text-navy-400" />
                            <span>{orNotAvailable(m.manufacturer)}</span>
                          </div>
                        </div>

                        <div className="mt-5 flex items-baseline justify-between rounded-2xl border border-navy-100 bg-navy-50/50 px-4 py-3">
                          <div>
                            <span className="text-[11px] font-semibold uppercase tracking-wider text-navy-400">
                              MRP
                            </span>
                            <div
                              className={
                                typeof m.mrp === 'number'
                                  ? 'font-mono text-2xl font-bold text-navy-900'
                                  : 'text-sm font-semibold text-navy-500'
                              }
                            >
                              {formatPrice(m.mrp)}
                            </div>
                          </div>
                          <div className="text-right">
                            <span className="text-[11px] font-semibold uppercase tracking-wider text-navy-400">
                              Pack Size
                            </span>
                            <div className="text-sm font-semibold text-navy-700">
                              {orNotAvailable(m.pack_size)}
                            </div>
                          </div>
                        </div>

                        <dl className="mt-4 space-y-2 text-xs">
                          {rows.map(([label, value, same]) => (
                            <div key={label} className="flex items-start justify-between gap-3">
                              <dt className="shrink-0 text-navy-500">{label}</dt>
                              <dd
                                className={`inline-flex items-start gap-1 text-right font-semibold ${
                                  same ? 'text-navy-800' : 'text-amber-700'
                                }`}
                              >
                                {same ? (
                                  <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-teal-600" aria-label="Same as searched medicine" />
                                ) : (
                                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-600" aria-label="Differs from searched medicine" />
                                )}
                                {value}
                              </dd>
                            </div>
                          ))}
                        </dl>

                        {alt.differences.length > 0 && (
                          <div className="mt-4 rounded-xl border border-amber-200 bg-amber-50/70 px-3 py-2.5 text-xs text-amber-900">
                            <p className="font-semibold">Differs from {med.brand_name}:</p>
                            <ul className="mt-1 list-disc space-y-0.5 pl-4">
                              {alt.differences.map((d) => (
                                <li key={d}>{d}</li>
                              ))}
                            </ul>
                            <p className="mt-1.5">Not a like-for-like substitute without medical advice.</p>
                          </div>
                        )}
                      </div>

                      <button
                        type="button"
                        aria-pressed={isCompared}
                        onClick={() => toggleCompare(m.id)}
                        className={`mt-5 flex w-full items-center justify-center gap-2 rounded-xl py-2.5 text-xs font-bold transition-all ${
                          isCompared
                            ? 'bg-teal-600 text-white shadow-teal-glow'
                            : 'border border-navy-200 bg-white text-navy-800 hover:border-teal-500 hover:bg-teal-50 hover:text-teal-800'
                        }`}
                      >
                        <Scale className="h-4 w-4" />
                        <span>{isCompared ? 'Added to comparison' : 'Compare side-by-side'}</span>
                      </button>
                    </article>
                  );
                })}
              </div>
            )}

            {/* Side-by-Side Comparison Table */}
            {compareIds.length > 0 && (
              <div className="mt-10 animate-fade-up rounded-3xl border border-teal-200 bg-white p-6 shadow-elevated sm:p-8 motion-reduce:animate-none">
                <div className="flex flex-col justify-between gap-3 border-b border-navy-100 pb-4 sm:flex-row sm:items-center">
                  <div className="flex items-center gap-2.5">
                    <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-50 text-teal-600">
                      <Scale className="h-5 w-5" />
                    </div>
                    <div>
                      <h4 className="font-display text-lg font-bold text-navy-900">
                        Side-by-side comparison ({compareIds.length}/{MAX_COMPARE} alternatives)
                      </h4>
                      <p className="text-xs text-navy-500">
                        Highlighted cells differ from {med.brand_name}.
                      </p>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setCompareIds([])}
                    className="self-start rounded-xl border border-navy-200 px-3 py-1.5 text-xs font-semibold text-navy-600 transition-colors hover:bg-navy-50 sm:self-auto"
                  >
                    Clear selection
                  </button>
                </div>

                <div className="mt-5 overflow-x-auto">
                  <table className="w-full min-w-[620px] border-collapse text-left text-sm">
                    <caption className="sr-only">
                      Comparison of {med.brand_name} with selected alternatives
                    </caption>
                    <thead>
                      <tr className="border-b border-navy-100">
                        <th scope="col" className="py-3 pr-4 text-xs font-semibold uppercase tracking-wider text-navy-400">
                          Parameter
                        </th>
                        {compareColumns.map((col, idx) => (
                          <th key={col.medicine.id} scope="col" className="px-4 py-3 align-top">
                            <span className="font-display font-bold text-navy-900">{col.medicine.brand_name}</span>
                            <div className="mt-1">
                              {idx === 0 ? (
                                <span className="rounded-full bg-navy-900 px-2 py-0.5 text-[10px] font-bold text-white">
                                  Searched medicine
                                </span>
                              ) : (
                                <MatchBadge level={col.match_level} />
                              )}
                            </div>
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-navy-100/70 text-xs sm:text-sm">
                      {COMPARE_ROWS.map((row) => {
                        const base = row.get(compareColumns[0].medicine);
                        return (
                          <tr key={row.label}>
                            <th scope="row" className="py-3 pr-4 text-left font-medium text-navy-500">
                              {row.label}
                            </th>
                            {compareColumns.map((col, idx) => {
                              const value = row.get(col.medicine);
                              const differs = idx > 0 && !row.plain && value !== base;
                              return (
                                <td
                                  key={col.medicine.id}
                                  className={`px-4 py-3 ${
                                    differs
                                      ? 'bg-amber-50 font-semibold text-amber-800'
                                      : 'text-navy-700'
                                  }`}
                                >
                                  {differs && <span className="sr-only">Differs: </span>}
                                  {value}
                                </td>
                              );
                            })}
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </section>
  );
}
