import React, { useState, useMemo, useRef, useEffect } from 'react';
import {
  Search,
  X,
  FlaskConical,
  Building2,
  BadgeCheck,
  TrendingDown,
  ArrowUpDown,
  Check,
  Scale,
  Info,
  Pill,
  Sparkles,
} from 'lucide-react';
import { MEDICINE_GROUPS, QUICK_SEARCH_CHIPS } from '../data/sampleMedicines';

export default function MedicineSearchSection({
  activeGroupId,
  onSelectGroup,
  externalSearch,
}) {
  const [query, setQuery] = useState('');
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [typeFilter, setTypeFilter] = useState('all'); // 'all' | 'originator' | 'generic'
  const [sortBy, setSortBy] = useState('price-asc'); // 'price-asc' | 'savings-desc' | 'reference'
  const [compareIds, setCompareIds] = useState([]);
  const searchContainerRef = useRef(null);

  // Sync external search trigger (from Hero search or Prescription Upload compare action)
  useEffect(() => {
    if (!externalSearch?.nonce || !externalSearch.query) return;
    setQuery(externalSearch.query);
    const q = externalSearch.query.toLowerCase();
    const matched = MEDICINE_GROUPS.find(
      (g) =>
        g.referenceBrand.toLowerCase().includes(q) ||
        g.activeIngredient.toLowerCase().includes(q) ||
        g.alternatives.some((a) => a.brandName.toLowerCase().includes(q))
    );
    if (matched) {
      onSelectGroup(matched.id);
      setCompareIds([]);
    }
  }, [externalSearch, onSelectGroup]);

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

  const currentGroup = useMemo(
    () => MEDICINE_GROUPS.find((g) => g.id === activeGroupId) || MEDICINE_GROUPS[0],
    [activeGroupId]
  );

  // Live search suggestions across brand names, active ingredients, and classes
  const suggestions = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return MEDICINE_GROUPS;
    return MEDICINE_GROUPS.filter(
      (g) =>
        g.referenceBrand.toLowerCase().includes(q) ||
        g.activeIngredient.toLowerCase().includes(q) ||
        g.therapeuticClass.toLowerCase().includes(q) ||
        g.alternatives.some(
          (a) =>
            a.brandName.toLowerCase().includes(q) ||
            a.manufacturer.toLowerCase().includes(q)
        )
    );
  }, [query]);

  // Filter & sort alternatives for the active group
  const displayedAlternatives = useMemo(() => {
    let list = [...currentGroup.alternatives];

    if (typeFilter === 'originator') {
      list = list.filter((a) => a.type === 'Originator Brand');
    } else if (typeFilter === 'generic') {
      list = list.filter((a) => a.type !== 'Originator Brand');
    }

    if (sortBy === 'price-asc') {
      list.sort((a, b) => a.price - b.price);
    } else if (sortBy === 'savings-desc') {
      list.sort((a, b) => b.savingsPct - a.savingsPct);
    } else if (sortBy === 'reference') {
      list.sort((a, b) =>
        a.type === 'Originator Brand' ? -1 : b.type === 'Originator Brand' ? 1 : a.price - b.price
      );
    }

    return list;
  }, [currentGroup, typeFilter, sortBy]);

  const selectedForCompare = useMemo(
    () => currentGroup.alternatives.filter((item) => compareIds.includes(item.id)),
    [currentGroup, compareIds]
  );

  const handleSelectSuggestion = (group) => {
    onSelectGroup(group.id);
    setQuery(group.referenceBrand);
    setDropdownOpen(false);
    setCompareIds([]);
  };

  const handleChipClick = (chip) => {
    setQuery(chip);
    const q = chip.toLowerCase();
    const matched = MEDICINE_GROUPS.find(
      (g) =>
        g.referenceBrand.toLowerCase().includes(q) ||
        g.activeIngredient.toLowerCase().includes(q)
    );
    if (matched) {
      onSelectGroup(matched.id);
      setCompareIds([]);
    }
    setDropdownOpen(false);
  };

  const toggleCompare = (altId) => {
    setCompareIds((prev) => {
      if (prev.includes(altId)) return prev.filter((id) => id !== altId);
      if (prev.length >= 3) return [...prev.slice(1), altId];
      return [...prev, altId];
    });
  };

  const handleGroupSwitch = (groupId) => {
    onSelectGroup(groupId);
    setCompareIds([]);
  };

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
            Instantly inspect exact salt composition and compare bioequivalent alternatives across
            verified manufacturers.
          </p>
        </div>

        {/* Search Input & Autocomplete Box */}
        <div ref={searchContainerRef} className="relative mx-auto mt-10 max-w-3xl">
          <div className="flex items-center rounded-2xl border border-navy-200 bg-white px-4 py-2 shadow-elevated transition-all focus-within:border-teal-500 focus-within:ring-4 focus-within:ring-teal-500/10">
            <Search className="h-5 w-5 shrink-0 text-teal-600" />
            <input
              type="text"
              value={query}
              onFocus={() => setDropdownOpen(true)}
              onChange={(e) => {
                setQuery(e.target.value);
                setDropdownOpen(true);
              }}
              placeholder="Type medicine name, active salt (e.g., Atorvastatin), or class..."
              className="w-full bg-transparent px-3 py-2.5 text-sm text-navy-900 placeholder:text-navy-400 focus:outline-none sm:text-base"
              aria-label="Search medicines and active ingredients"
            />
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
          {dropdownOpen && (
            <div className="absolute left-0 right-0 z-30 mt-2 overflow-hidden rounded-2xl border border-navy-100 bg-white shadow-elevated">
              <div className="border-b border-navy-100 bg-navy-50/50 px-4 py-2 text-xs font-semibold uppercase tracking-wider text-navy-500">
                {suggestions.length > 0
                  ? `Matching Formulations (${suggestions.length})`
                  : 'No direct match in sample catalog'}
              </div>
              {suggestions.length > 0 ? (
                <ul className="max-h-72 divide-y divide-navy-100/70 overflow-y-auto">
                  {suggestions.map((group) => (
                    <li key={group.id}>
                      <button
                        type="button"
                        onClick={() => handleSelectSuggestion(group)}
                        className="flex w-full items-center justify-between px-4 py-3 text-left transition-colors hover:bg-teal-50/60"
                      >
                        <div>
                          <p className="text-sm font-bold text-navy-900">
                            {group.referenceBrand}{' '}
                            <span className="font-normal text-navy-500">
                              • {group.dosageForm}
                            </span>
                          </p>
                          <p className="mt-0.5 text-xs font-medium text-teal-700">
                            Active Salt: {group.activeIngredient} ({group.strength})
                          </p>
                        </div>
                        <span className="rounded-full bg-navy-100 px-2.5 py-1 text-xs font-semibold text-navy-700">
                          {group.alternatives.length} brands
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              ) : (
                <div className="px-4 py-6 text-center text-sm text-navy-500">
                  Try searching{' '}
                  <button
                    type="button"
                    onClick={() => handleChipClick('Lipitor 20mg')}
                    className="font-semibold text-teal-700 underline"
                  >
                    Lipitor 20mg
                  </button>
                  ,{' '}
                  <button
                    type="button"
                    onClick={() => handleChipClick('Metformin 500')}
                    className="font-semibold text-teal-700 underline"
                  >
                    Metformin 500
                  </button>{' '}
                  or{' '}
                  <button
                    type="button"
                    onClick={() => handleChipClick('Augmentin 625')}
                    className="font-semibold text-teal-700 underline"
                  >
                    Augmentin 625
                  </button>
                  .
                </div>
              )}
            </div>
          )}

          {/* Quick Sample Chips */}
          <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
            <span className="text-xs font-semibold text-navy-500">Quick sample lookups:</span>
            {QUICK_SEARCH_CHIPS.map((chip) => {
              const isSelected = currentGroup.referenceBrand
                .toLowerCase()
                .includes(chip.split(' ')[0].toLowerCase());
              return (
                <button
                  key={chip}
                  type="button"
                  onClick={() => handleChipClick(chip)}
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

        {/* Active Molecule Clinical Banner */}
        <div className="mt-10 rounded-3xl border border-navy-100 bg-white p-6 shadow-soft sm:p-7">
          <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-center">
            <div className="space-y-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-full bg-teal-50 px-3 py-1 text-xs font-bold text-teal-800">
                  <FlaskConical className="h-3.5 w-3.5 text-teal-600" />
                  {currentGroup.activeIngredient}
                </span>
                <span className="rounded-full bg-navy-100 px-3 py-1 font-mono text-xs font-semibold text-navy-800">
                  {currentGroup.strength}
                </span>
                <span className="rounded-full border border-navy-100 bg-white px-3 py-1 text-xs font-medium text-navy-600">
                  {currentGroup.dosageForm}
                </span>
              </div>

              <h3 className="font-display text-2xl font-bold text-navy-900">
                Alternatives for {currentGroup.referenceBrand}
              </h3>
              <p className="text-xs font-semibold uppercase tracking-wider text-teal-700">
                {currentGroup.therapeuticClass}
              </p>
              <p className="max-w-3xl text-sm leading-relaxed text-navy-600">
                {currentGroup.clinicalNote}
              </p>
            </div>

            {/* Molecule Switcher Pills for quick exploration */}
            <div className="flex shrink-0 flex-col gap-2 rounded-2xl border border-navy-100 bg-navy-50/60 p-4 lg:w-72">
              <span className="text-xs font-semibold uppercase tracking-wider text-navy-500">
                Switch Molecule Group
              </span>
              <div className="flex flex-wrap gap-1.5">
                {MEDICINE_GROUPS.map((g) => (
                  <button
                    key={g.id}
                    type="button"
                    onClick={() => handleGroupSwitch(g.id)}
                    className={`rounded-lg px-2.5 py-1 text-xs font-semibold transition-colors ${
                      g.id === currentGroup.id
                        ? 'bg-teal-600 text-white'
                        : 'bg-white text-navy-700 hover:bg-teal-50 hover:text-teal-800'
                    }`}
                  >
                    {g.referenceBrand.split(' ')[0]}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Filter & Sort Controls */}
          <div className="mt-6 flex flex-col justify-between gap-3 border-t border-navy-100 pt-5 sm:flex-row sm:items-center">
            <div className="flex flex-wrap items-center gap-2">
              {[
                { key: 'all', label: `All Brands (${currentGroup.alternatives.length})` },
                { key: 'originator', label: 'Originator Brand' },
                { key: 'generic', label: 'Bioequivalent Alternatives' },
              ].map((tab) => (
                <button
                  key={tab.key}
                  type="button"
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
              <ArrowUpDown className="h-4 w-4 text-navy-400" />
              <label htmlFor="sort-alternatives" className="text-xs font-medium text-navy-500">
                Sort:
              </label>
              <select
                id="sort-alternatives"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value)}
                className="rounded-xl border border-navy-200 bg-white px-3 py-1.5 text-xs font-semibold text-navy-800 focus:border-teal-500 focus:outline-none"
              >
                <option value="price-asc">Lowest Price</option>
                <option value="savings-desc">Highest Savings %</option>
                <option value="reference">Reference Brand First</option>
              </select>
            </div>
          </div>
        </div>

        {/* Alternatives Cards Grid */}
        <div className="mt-6 grid gap-5 md:grid-cols-2 lg:grid-cols-3">
          {displayedAlternatives.map((alt) => {
            const isOriginator = alt.type === 'Originator Brand';
            const isCompared = compareIds.includes(alt.id);

            return (
              <article
                key={alt.id}
                className={`group flex flex-col justify-between rounded-3xl border bg-white p-6 shadow-soft transition-all duration-300 hover:-translate-y-1 hover:shadow-elevated ${
                  isCompared
                    ? 'border-teal-500 ring-2 ring-teal-500/20'
                    : 'border-navy-100 hover:border-teal-300'
                }`}
              >
                <div>
                  {/* Top Badges Row */}
                  <div className="flex items-start justify-between gap-2">
                    <span
                      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-bold ${
                        isOriginator
                          ? 'bg-navy-900 text-white'
                          : 'bg-teal-50 text-teal-800'
                      }`}
                    >
                      <Pill className="h-3 w-3" />
                      {alt.type}
                    </span>

                    {alt.savingsPct > 0 ? (
                      <span className="inline-flex items-center gap-1 rounded-full bg-teal-600 px-2.5 py-1 text-xs font-bold text-white shadow-sm">
                        <TrendingDown className="h-3.5 w-3.5" />
                        Save {alt.savingsPct}%
                      </span>
                    ) : (
                      <span className="rounded-full border border-navy-200 bg-navy-50 px-2.5 py-1 text-[11px] font-semibold text-navy-600">
                        Reference Price
                      </span>
                    )}
                  </div>

                  {/* Brand Name & Manufacturer */}
                  <div className="mt-4">
                    <h4 className="font-display text-xl font-bold text-navy-900">
                      {alt.brandName}
                    </h4>
                    <div className="mt-1 flex items-center gap-1.5 text-xs font-medium text-navy-500">
                      <Building2 className="h-3.5 w-3.5 text-navy-400" />
                      <span>{alt.manufacturer}</span>
                    </div>
                  </div>

                  {/* Price & Pack Box */}
                  <div className="mt-5 flex items-baseline justify-between rounded-2xl border border-navy-100 bg-navy-50/50 px-4 py-3">
                    <div>
                      <span className="text-[11px] font-semibold uppercase tracking-wider text-navy-400">
                        Est. Pack Price
                      </span>
                      <div className="font-mono text-2xl font-bold text-navy-900">
                        ${alt.price.toFixed(2)}
                      </div>
                    </div>
                    <div className="text-right">
                      <span className="text-[11px] font-semibold uppercase tracking-wider text-navy-400">
                        Pack Size
                      </span>
                      <div className="text-sm font-semibold text-navy-700">{alt.packSize}</div>
                    </div>
                  </div>

                  {/* Technical Spec Rows */}
                  <dl className="mt-4 space-y-2 text-xs">
                    <div className="flex items-center justify-between">
                      <dt className="text-navy-500">Active Match</dt>
                      <dd className="inline-flex items-center gap-1 font-semibold text-teal-700">
                        <BadgeCheck className="h-3.5 w-3.5" />
                        {alt.activeMatch} ({alt.strength})
                      </dd>
                    </div>
                    <div className="flex items-center justify-between">
                      <dt className="text-navy-500">Bioequivalence</dt>
                      <dd className="font-mono font-semibold text-navy-800">
                        {alt.bioequivalence}
                      </dd>
                    </div>
                    <div className="flex items-center justify-between">
                      <dt className="text-navy-500">Release Profile</dt>
                      <dd className="font-medium text-navy-800">{alt.releaseProfile}</dd>
                    </div>
                    <div className="flex items-center justify-between">
                      <dt className="text-navy-500">Quality Standard</dt>
                      <dd className="font-semibold text-navy-800">{alt.certification}</dd>
                    </div>
                  </dl>

                  {/* Highlights */}
                  <ul className="mt-4 space-y-1.5 border-t border-navy-100 pt-3.5">
                    {alt.highlights.map((note) => (
                      <li key={note} className="flex items-start gap-2 text-xs text-navy-600">
                        <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-teal-600" />
                        <span>{note}</span>
                      </li>
                    ))}
                  </ul>
                </div>

                {/* Compare Toggle Action */}
                <button
                  type="button"
                  onClick={() => toggleCompare(alt.id)}
                  className={`mt-5 flex w-full items-center justify-center gap-2 rounded-xl py-2.5 text-xs font-bold transition-all ${
                    isCompared
                      ? 'bg-teal-600 text-white shadow-teal-glow'
                      : 'border border-navy-200 bg-white text-navy-800 hover:border-teal-500 hover:bg-teal-50 hover:text-teal-800'
                  }`}
                >
                  <Scale className="h-4 w-4" />
                  <span>{isCompared ? 'Added to Compare' : 'Compare Side-by-Side'}</span>
                </button>
              </article>
            );
          })}
        </div>

        {/* Interactive Side-by-Side Comparison Matrix */}
        {selectedForCompare.length > 0 && (
          <div className="mt-10 animate-fade-up rounded-3xl border border-teal-200 bg-white p-6 shadow-elevated sm:p-8">
            <div className="flex flex-col justify-between gap-3 border-b border-navy-100 pb-4 sm:flex-row sm:items-center">
              <div className="flex items-center gap-2.5">
                <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-teal-50 text-teal-600">
                  <Sparkles className="h-5 w-5" />
                </div>
                <div>
                  <h4 className="font-display text-lg font-bold text-navy-900">
                    Side-by-Side Brand Comparison ({selectedForCompare.length}/3)
                  </h4>
                  <p className="text-xs text-navy-500">
                    Comparing brands sharing {currentGroup.activeIngredient} ({currentGroup.strength})
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setCompareIds([])}
                className="self-start rounded-xl border border-navy-200 px-3 py-1.5 text-xs font-semibold text-navy-600 transition-colors hover:bg-navy-50 sm:self-auto"
              >
                Clear Selection
              </button>
            </div>

            {selectedForCompare.length === 1 ? (
              <div className="mt-4 flex items-center gap-2 rounded-2xl bg-teal-50/70 px-4 py-3 text-xs font-medium text-teal-800">
                <Info className="h-4 w-4 shrink-0 text-teal-600" />
                <span>
                  Select at least one more brand card above to compare formulations side-by-side.
                </span>
              </div>
            ) : (
              <div className="mt-5 overflow-x-auto">
                <table className="w-full min-w-[540px] border-collapse text-left text-sm">
                  <thead>
                    <tr className="border-b border-navy-100">
                      <th className="py-3 pr-4 text-xs font-semibold uppercase tracking-wider text-navy-400">
                        Parameter
                      </th>
                      {selectedForCompare.map((item) => (
                        <th key={item.id} className="px-4 py-3 font-display font-bold text-navy-900">
                          {item.brandName}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-navy-100/70 text-xs sm:text-sm">
                    <tr>
                      <td className="py-3 pr-4 font-medium text-navy-500">Category</td>
                      {selectedForCompare.map((item) => (
                        <td key={item.id} className="px-4 py-3 font-semibold text-navy-800">
                          {item.type}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-3 pr-4 font-medium text-navy-500">Manufacturer</td>
                      {selectedForCompare.map((item) => (
                        <td key={item.id} className="px-4 py-3 text-navy-700">
                          {item.manufacturer}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-3 pr-4 font-medium text-navy-500">Pack Price</td>
                      {selectedForCompare.map((item) => (
                        <td key={item.id} className="px-4 py-3 font-mono font-bold text-navy-900">
                          ${item.price.toFixed(2)}{' '}
                          {item.savingsPct > 0 && (
                            <span className="ml-1 rounded-md bg-teal-50 px-1.5 py-0.5 font-sans text-xs font-bold text-teal-700">
                              -{item.savingsPct}%
                            </span>
                          )}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-3 pr-4 font-medium text-navy-500">Bioequivalence</td>
                      {selectedForCompare.map((item) => (
                        <td key={item.id} className="px-4 py-3 font-mono font-semibold text-teal-700">
                          {item.bioequivalence}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-3 pr-4 font-medium text-navy-500">Release Profile</td>
                      {selectedForCompare.map((item) => (
                        <td key={item.id} className="px-4 py-3 text-navy-700">
                          {item.releaseProfile}
                        </td>
                      ))}
                    </tr>
                    <tr>
                      <td className="py-3 pr-4 font-medium text-navy-500">Certification</td>
                      {selectedForCompare.map((item) => (
                        <td key={item.id} className="px-4 py-3 text-navy-700">
                          {item.certification}
                        </td>
                      ))}
                    </tr>
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
