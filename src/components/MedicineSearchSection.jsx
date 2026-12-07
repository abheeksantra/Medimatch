import React, { useState, useRef, useEffect, useCallback } from 'react';
import {
  Search,
  X,
  FlaskConical,
  Building2,
  Info,
  Pill,
  AlertTriangle,
  Loader2,
  Database,
  ServerCrash,
  Layers,
  ChevronLeft,
  ChevronRight,
  ArrowRight,
  Tag,
  ShieldQuestion,
} from 'lucide-react';
import {
  searchMedicines,
  listMedicines,
  getMedicine,
  getCategories,
  listComparisonGroups,
  getComparisonGroup,
} from '../services/api';
import { orNotAvailable, formatSourceDate, splitCodes, CATALOGUE_MATCH_LABEL } from '../lib/format';

const QUICK_SEARCH_CHIPS = ['Omniclav', 'Metformin', 'Atorvastatin', 'Pantoprazole', 'Cetirizine'];
const RESULTS_PAGE_SIZE = 10;

function CatalogueBadge() {
  return (
    <span className="inline-flex items-center gap-1 whitespace-nowrap rounded-full border border-line-strong bg-subtle px-2.5 py-0.5 text-[11px] font-semibold text-ink-soft">
      <Database className="h-3 w-3" />
      C-DAC catalogue
    </span>
  );
}

function LicenceBadge({ status }) {
  return (
    <span
      title="Licence status as recorded in the C-DAC BrandMaster source. This record is not shown as regulator-verified."
      className="inline-flex items-center gap-1 whitespace-nowrap rounded-full border border-warn-line bg-warn-soft px-2.5 py-0.5 text-[11px] font-semibold text-warn"
    >
      <ShieldQuestion className="h-3 w-3" />
      Licence status: {status || 'UNKNOWN'}
    </span>
  );
}

const ALIAS_TYPE_STYLES = {
  generic_name: 'border-accent-line bg-accent-soft text-accent-strong',
  synonym: 'border-accent-line bg-accent-soft text-accent-strong',
  brand_name: 'border-line-strong bg-subtle text-ink-soft',
  spelling_variant: 'border-warn-line bg-warn-soft text-warn',
  ocr_variant: 'border-warn-line bg-warn-soft text-warn',
};

// How the backend read the search text: recognised names (and what kind of
// name each is), exact strength / form filters, and a spelling suggestion
// that is only applied when the user clicks it.
function QueryInterpretation({ interp, onSearch }) {
  if (!interp) return null;
  const filters = [
    ...interp.strengths.map((s) => `Strength ${s}`),
    interp.dosage_form && `Form: ${interp.dosage_form}`,
    interp.route && `Route: ${interp.route}`,
    interp.release && `Release: ${interp.release}`,
  ].filter(Boolean);
  const hasContent =
    interp.terms.length || filters.length || interp.notes.length || interp.suggestion || interp.also_known_as.length;
  if (!hasContent) return null;

  return (
    <div className="mt-4 space-y-2.5 rounded-2xl border border-line bg-subtle/60 px-4 py-3 text-xs" aria-live="polite">
      {interp.suggestion && (
        <div className="flex flex-wrap items-center gap-2 rounded-xl border border-warn-line bg-warn-soft px-3 py-2 text-warn">
          <AlertTriangle className="h-4 w-4 shrink-0 text-warn-icon" />
          <span>
            No catalogue name matches “{interp.suggestion.entered}”. Did you mean{' '}
            <strong>{interp.suggestion.suggested}</strong>
            {interp.suggestion.resolves_to.length > 0 &&
              interp.suggestion.resolves_to[0] !== interp.suggestion.suggested &&
              ` (${interp.suggestion.resolves_to.join(' + ')})`}
            ?
          </span>
          <button
            type="button"
            onClick={() => onSearch(interp.suggestion.query)}
            className="rounded-lg bg-primary px-2.5 py-1 font-semibold text-on-primary hover:bg-accent"
          >
            Search “{interp.suggestion.query}”
          </button>
        </div>
      )}

      {interp.terms.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-semibold text-faint">Searching for:</span>
          {interp.terms.map((t, idx) => (
            <span
              key={`${t.text}-${idx}`}
              title={[t.note, t.source_reference && `Source: ${t.source_reference}`].filter(Boolean).join(' ')}
              className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-0.5 font-semibold ${
                ALIAS_TYPE_STYLES[t.alias_type] || ALIAS_TYPE_STYLES.brand_name
              }`}
            >
              {t.text}
              {t.resolves_to.length > 0 && t.resolves_to.join(' + ').toLowerCase() !== t.text.toLowerCase() && (
                <>
                  <ArrowRight className="h-3 w-3" />
                  {t.resolves_to.join(' + ')}
                </>
              )}
              <span className="font-normal opacity-80">· {t.alias_type_label}</span>
            </span>
          ))}
          {filters.map((f) => (
            <span key={f} className="rounded-full border border-line-strong bg-card px-2.5 py-0.5 font-semibold text-ink-soft">
              {f}
            </span>
          ))}
          {interp.composition && (
            <span className="rounded-full border border-line bg-card px-2.5 py-0.5 text-muted">
              {interp.composition === 'exact' ? 'Same ingredients only' : 'Including combination products'}
            </span>
          )}
        </div>
      )}
      {interp.terms.length === 0 && filters.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {filters.map((f) => (
            <span key={f} className="rounded-full border border-line-strong bg-card px-2.5 py-0.5 font-semibold text-ink-soft">
              {f}
            </span>
          ))}
        </div>
      )}

      {[...interp.terms.map((t) => t.note).filter(Boolean), ...interp.also_known_as, ...interp.notes].map((note) => (
        <p key={note} className="flex items-start gap-1.5 text-muted">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" />
          {note}
        </p>
      ))}
    </div>
  );
}

function CategoryBadge({ category }) {
  if (!category) return null;
  return (
    <span
      title="Heuristic demo browsing label, not an official therapeutic classification"
      className="inline-flex items-center gap-1 whitespace-nowrap rounded-full border border-line bg-card px-2.5 py-0.5 text-[11px] font-medium text-muted"
    >
      <Tag className="h-3 w-3" />
      {category} <span className="text-faint">(demo label)</span>
    </span>
  );
}

function Pager({ pagination, onPage, label }) {
  if (!pagination || pagination.total_pages <= 1) return null;
  const { page, total_pages: totalPages } = pagination;
  return (
    <nav aria-label={label} className="mt-5 flex items-center justify-center gap-3 text-xs font-semibold">
      <button
        type="button"
        onClick={() => onPage(page - 1)}
        disabled={page <= 1}
        className="inline-flex items-center gap-1 rounded-xl border border-line-strong bg-card px-3 py-1.5 text-ink-soft transition-colors hover:bg-subtle disabled:cursor-not-allowed disabled:opacity-40"
      >
        <ChevronLeft className="h-4 w-4" /> Previous
      </button>
      <span className="text-muted">
        Page {page} of {totalPages}
      </span>
      <button
        type="button"
        onClick={() => onPage(page + 1)}
        disabled={page >= totalPages}
        className="inline-flex items-center gap-1 rounded-xl border border-line-strong bg-card px-3 py-1.5 text-ink-soft transition-colors hover:bg-subtle disabled:cursor-not-allowed disabled:opacity-40"
      >
        Next <ChevronRight className="h-4 w-4" />
      </button>
    </nav>
  );
}

function Field({ label, children }) {
  return (
    <div>
      <dt className="text-[11px] font-semibold uppercase tracking-wider text-faint">{label}</dt>
      <dd className="break-words font-medium text-ink-soft">{children}</dd>
    </div>
  );
}

/** Source clinical text from GenericMaster, collapsed by default. */
function ClinicalText({ generic }) {
  const sections = [
    ['Therapeutic role', generic.therapeutic_role],
    ['Indication', generic.indication],
    ['Contra-indication', generic.contra_indication],
    ['Interaction with drugs', generic.interaction_with_drugs],
  ].filter(([, v]) => v);
  if (sections.length === 0) return null;
  return (
    <details className="group mt-5 rounded-2xl border border-line bg-subtle/50 px-4 py-3">
      <summary className="cursor-pointer list-none text-xs font-semibold text-ink-soft">
        <span className="inline-flex items-center gap-1.5">
          <Info className="h-3.5 w-3.5 text-accent" />
          Source clinical text (not medical advice)
          <ChevronRight className="h-3.5 w-3.5 transition-transform group-open:rotate-90" />
        </span>
      </summary>
      <p className="mt-2 text-[11px] text-warn">{generic.clinical_text_notice}</p>
      <dl className="mt-3 space-y-3 text-xs leading-relaxed">
        {sections.map(([label, value]) => (
          <div key={label}>
            <dt className="font-semibold text-muted">{label}</dt>
            <dd className="mt-0.5 whitespace-pre-line text-ink-soft">{value}</dd>
          </div>
        ))}
      </dl>
    </details>
  );
}

/** Comparison group: generic formulation + its four catalogue-linked brands. */
function ComparisonGroupPanel({ group, activeId, onOpenMedicine }) {
  const rows = [
    ['Brand (source label)', (b) => b.brand_name],
    ['Product', (b) => b.product_name],
    ['Manufacturer / supplier', (b) => b.manufacturer],
    ['Supplier country', (b) => orNotAvailable(b.supplier.country)],
    ['Dose form', (b) => orNotAvailable(b.generic.dose_form_names)],
    ['Route code(s)', (b) => splitCodes(b.generic.route_of_administration_codes)],
    ['Licence status (source)', (b) => b.license_status],
    ['Source last updated', (b) => formatSourceDate(b.source_last_updated_on)],
    ['C-DAC Brand ID', (b) => <span className="font-mono">{b.id}</span>],
  ];
  return (
    <div className="mt-8 rounded-3xl border border-accent-line bg-card p-6 shadow-elevated sm:p-8">
      <div className="flex flex-col justify-between gap-4 border-b border-line pb-5 lg:flex-row lg:items-start">
        <div className="flex items-start gap-3">
          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-accent-soft text-accent">
            <Layers className="h-5 w-5" />
          </div>
          <div>
            <p className="text-xs font-semibold uppercase tracking-wider text-muted">
              Comparison group {group.id} · {CATALOGUE_MATCH_LABEL}
            </p>
            <h4 className="mt-1 font-display text-lg font-bold text-ink">{group.generic.name}</h4>
            <div className="mt-2 flex flex-wrap gap-2">
              <CategoryBadge category={group.category} />
              <span className="rounded-full bg-subtle-strong px-2.5 py-0.5 text-[11px] font-semibold text-ink-soft">
                {group.brands.length} catalogue-linked brands
              </span>
            </div>
          </div>
        </div>
        <dl className="grid shrink-0 grid-cols-2 gap-x-6 gap-y-2 text-xs lg:w-96">
          <Field label="C-DAC Generic ID">
            <span className="font-mono">{group.generic.id}</span>
          </Field>
          <Field label="Dose form">{orNotAvailable(group.generic.dose_form_names)}</Field>
          <Field label="Substance IDs">
            <span className="font-mono">{splitCodes(group.generic.substance_identifiers)}</span>
          </Field>
          <Field label="Route code(s)">
            <span className="font-mono">{splitCodes(group.generic.route_of_administration_codes)}</span>
          </Field>
        </dl>
      </div>

      <div className="mt-5 flex items-start gap-2.5 rounded-2xl border border-warn-line bg-warn-soft/70 px-4 py-3 text-xs leading-relaxed text-warn">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warn-icon" />
        <span>
          These brands are grouped because they share one <strong>C-DAC Generic Identifier</strong>{' '}
          (a catalogue match). That is a data-linkage rule, <strong>not</strong> evidence that they
          are clinically interchangeable for every patient. Always consult your doctor or
          pharmacist before changing a medicine.
        </span>
      </div>

      <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {group.brands.map((b) => {
          const active = b.id === activeId;
          return (
            <article
              key={b.id}
              className={`flex flex-col justify-between rounded-2xl border p-4 transition-all ${
                active ? 'border-accent bg-accent-soft/40 ring-2 ring-accent/20' : 'border-line bg-card hover:border-accent'
              }`}
            >
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-semibold uppercase tracking-wider text-faint">
                    Brand {b.comparison_position} of {group.brands.length}
                  </span>
                  {active && (
                    <span className="rounded-full bg-primary px-2 py-0.5 text-[10px] font-bold text-on-primary">
                      Viewing
                    </span>
                  )}
                </div>
                <h5 className="mt-2 font-display text-base font-bold text-ink">{b.product_name}</h5>
                <p className="mt-0.5 text-xs text-muted">{b.brand_name}</p>
                <p className="mt-2 flex items-center gap-1.5 text-xs font-medium text-ink-soft">
                  <Building2 className="h-3.5 w-3.5 shrink-0 text-faint" />
                  {b.manufacturer}
                </p>
              </div>
              {!active && (
                <button
                  type="button"
                  onClick={() => onOpenMedicine(b.id)}
                  className="mt-4 inline-flex items-center justify-center gap-1.5 rounded-xl border border-line-strong bg-card py-2 text-xs font-semibold text-ink-soft transition-colors hover:border-accent hover:bg-accent-soft hover:text-accent-strong"
                >
                  View details <ArrowRight className="h-3.5 w-3.5" />
                </button>
              )}
            </article>
          );
        })}
      </div>

      <div className="mt-6 overflow-x-auto">
        <table className="w-full min-w-[720px] border-collapse text-left text-xs sm:text-sm">
          <caption className="sr-only">Catalogue fields for the brands in comparison group {group.id}</caption>
          <thead>
            <tr className="border-b border-line">
              <th scope="col" className="py-3 pr-4 text-xs font-semibold uppercase tracking-wider text-faint">
                Field
              </th>
              {group.brands.map((b) => (
                <th key={b.id} scope="col" className="px-3 py-3 align-top font-display font-bold text-ink">
                  {b.product_name}
                </th>
              ))}
            </tr>
          </thead>
          <tbody className="divide-y divide-line/70">
            {rows.map(([label, get]) => (
              <tr key={label}>
                <th scope="row" className="py-2.5 pr-4 text-left font-medium text-muted">
                  {label}
                </th>
                {group.brands.map((b) => (
                  <td key={b.id} className={`px-3 py-2.5 ${b.id === activeId ? 'font-semibold text-ink' : 'text-ink-soft'}`}>
                    {get(b)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-4 text-[11px] text-faint">
        No price, MRP, pack size, stock or pharmacy availability is present in the source data, so
        none is shown. {group.comparison_note}
      </p>
    </div>
  );
}

export default function MedicineSearchSection({ externalSearch }) {
  const [query, setQuery] = useState('');
  const [category, setCategory] = useState('');
  const [categories, setCategories] = useState([]);

  const [suggestions, setSuggestions] = useState([]);
  const [suggestState, setSuggestState] = useState('idle'); // idle | loading | done | error
  const [suggestMeta, setSuggestMeta] = useState(null); // query_interpretation of the live search
  const [dropdownOpen, setDropdownOpen] = useState(false);
  const [highlighted, setHighlighted] = useState(-1);

  // Paginated result list (brands or comparison groups)
  const [results, setResults] = useState(null); // { mode, q, category, items, pagination }
  const [resultsState, setResultsState] = useState('idle'); // idle | loading | done | error

  // Detail view: a medicine (with its group) or a group on its own
  const [view, setView] = useState(null); // { medicine, group } | { medicine: null, group }
  const [detailState, setDetailState] = useState('idle');
  const [errorMessage, setErrorMessage] = useState('');

  const searchContainerRef = useRef(null);
  const latestQueryRef = useRef('');
  const detailRef = useRef(null);

  useEffect(() => {
    getCategories()
      .then((data) => setCategories(data.categories))
      .catch(() => setCategories([]));
  }, []);

  const scrollToDetail = () => {
    requestAnimationFrame(() => detailRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }));
  };

  // ---- Loading a medicine + its comparison group -------------------------
  const openMedicine = useCallback(async (medicineId) => {
    setDetailState('loading');
    setErrorMessage('');
    setDropdownOpen(false);
    try {
      const detail = await getMedicine(medicineId);
      const groupId = detail.comparison_group?.id;
      const group = groupId ? await getComparisonGroup(groupId) : null;
      setView({ medicine: detail.medicine, group });
      setDetailState('done');
      scrollToDetail();
    } catch (err) {
      setErrorMessage(err.message);
      setDetailState('error');
    }
  }, []);

  const openGroup = useCallback(async (groupId) => {
    setDetailState('loading');
    setErrorMessage('');
    try {
      const group = await getComparisonGroup(groupId);
      setView({ medicine: null, group });
      setDetailState('done');
      scrollToDetail();
    } catch (err) {
      setErrorMessage(err.message);
      setDetailState('error');
    }
  }, []);

  // ---- Paginated results -------------------------------------------------
  const runSearch = useCallback(async ({ q, cat, mode = 'brands', page = 1, autoOpen = false }) => {
    setDropdownOpen(false);
    setResultsState('loading');
    setErrorMessage('');
    try {
      const params = { q: q.trim(), category: cat, page, pageSize: RESULTS_PAGE_SIZE };
      const data = mode === 'groups' ? await listComparisonGroups(params) : await listMedicines(params);
      const items = mode === 'groups' ? data.groups : data.medicines;
      setResults({
        mode,
        q: q.trim(),
        category: cat,
        items,
        pagination: data.pagination,
        interpretation: data.query_interpretation || null,
      });
      setResultsState('done');
      // A single brand hit opens straight away (e.g. hero search for an exact brand)
      if (autoOpen && mode === 'brands' && data.pagination.total === 1) {
        openMedicine(items[0].id);
      }
    } catch (err) {
      setErrorMessage(err.message);
      setResultsState('error');
    }
  }, [openMedicine]);

  const submitSearch = useCallback(
    (text, cat = category) => {
      setQuery(text);
      runSearch({ q: text, cat, mode: results?.mode || 'brands', autoOpen: true });
    },
    [category, runSearch, results?.mode]
  );

  // ---- External triggers (hero search, prescription "View details") ------
  useEffect(() => {
    if (!externalSearch?.nonce) return;
    if (externalSearch.medicineId) {
      openMedicine(externalSearch.medicineId);
    } else if (externalSearch.query) {
      setQuery(externalSearch.query);
      runSearch({ q: externalSearch.query, cat: '', mode: 'brands', autoOpen: true });
      setCategory('');
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [externalSearch]);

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
        const data = await searchMedicines(q, { limit: 8, category, signal: controller.signal, partial: true });
        if (latestQueryRef.current !== q) return;
        setSuggestions(data.medicines);
        setSuggestMeta(data.query_interpretation || null);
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
  }, [query, dropdownOpen, category]);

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
        openMedicine(suggestions[highlighted].id);
      } else {
        submitSearch(query);
      }
    } else if (e.key === 'Escape') {
      setDropdownOpen(false);
    }
  };

  const handleCategoryChange = (value) => {
    setCategory(value);
    runSearch({ q: query, cat: value, mode: results?.mode || 'brands' });
  };

  const switchMode = (mode) => {
    runSearch({ q: results?.q ?? query, cat: results?.category ?? category, mode });
  };

  const med = view?.medicine;
  const group = view?.group;
  const listboxId = 'medicine-search-listbox';

  return (
    <section id="search-medicines" className="border-y border-line/80 bg-subtle/40 py-16 sm:py-24">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        {/* Section Header */}
        <div className="mx-auto max-w-2xl text-center">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-accent-line bg-accent-soft px-3.5 py-1 text-xs font-semibold uppercase tracking-wider text-accent-strong">
            <Search className="h-3.5 w-3.5 text-accent" />
            Medicine Catalogue & Comparison Groups
          </span>
          <h2 className="mt-4 font-display text-3xl font-extrabold tracking-tight text-ink sm:text-4xl">
            Search brands, generics and manufacturers
          </h2>
          <p className="mt-3 text-base text-muted">
            Search 1,200 brand records from the C-DAC catalogue, then open a comparison group to see
            the four brands linked to the same C-DAC generic formulation record.
          </p>
        </div>

        {/* Search Input & Autocomplete Box */}
        <div ref={searchContainerRef} className="relative mx-auto mt-10 max-w-3xl">
          <div className="flex flex-col gap-2 sm:flex-row">
            <div className="flex flex-1 items-center rounded-2xl border border-line-strong bg-card px-4 py-2 shadow-elevated transition-all focus-within:border-accent focus-within:ring-4 focus-within:ring-accent/10">
              <Search className="h-5 w-5 shrink-0 text-accent" aria-hidden="true" />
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
                maxLength={100}
                onFocus={() => setDropdownOpen(true)}
                onKeyDown={handleKeyDown}
                onChange={(e) => {
                  setQuery(e.target.value);
                  setDropdownOpen(true);
                }}
                placeholder="Brand, generic, product or manufacturer (e.g., Omniclav, Metformin, Cipla)..."
                className="w-full bg-transparent px-3 py-2.5 text-sm text-ink placeholder:text-faint focus:outline-none sm:text-base"
                aria-label="Search medicines by brand, generic, product or manufacturer"
              />
              {suggestState === 'loading' && (
                <Loader2 className="h-4 w-4 animate-spin text-faint" aria-label="Searching" />
              )}
              {query && (
                <button
                  type="button"
                  onClick={() => {
                    setQuery('');
                    setDropdownOpen(true);
                  }}
                  className="rounded-lg p-1.5 text-faint transition-colors hover:bg-subtle hover:text-ink-soft"
                  aria-label="Clear search"
                >
                  <X className="h-4 w-4" />
                </button>
              )}
            </div>
            <select
              value={category}
              onChange={(e) => handleCategoryChange(e.target.value)}
              aria-label="Filter by category (heuristic demo label)"
              title="Categories are heuristic demo labels, not official therapeutic classifications"
              className="rounded-2xl border border-line-strong bg-card px-3 py-3 text-sm font-medium text-ink-soft shadow-elevated focus:border-accent focus:outline-none sm:w-56"
            >
              <option value="">All categories</option>
              {categories.map((c) => (
                <option key={c.category} value={c.category}>
                  {c.category} ({c.brand_count})
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => submitSearch(query)}
              className="rounded-2xl bg-primary px-5 py-3 text-sm font-semibold text-on-primary shadow-sm transition-colors hover:bg-accent"
            >
              Search
            </button>
          </div>

          {/* Live Autocomplete Dropdown */}
          {dropdownOpen && query.trim().length >= 2 && suggestState !== 'idle' && (
            <div className="absolute left-0 right-0 z-30 mt-2 overflow-hidden rounded-2xl border border-line bg-card shadow-elevated">
              <div className="border-b border-line bg-subtle/50 px-4 py-2 text-xs font-semibold uppercase tracking-wider text-muted">
                {suggestState === 'loading' && 'Searching…'}
                {suggestState === 'error' && 'Search unavailable'}
                {suggestState === 'done' &&
                  (suggestions.length > 0
                    ? `Top matches (${suggestions.length})`
                    : suggestMeta?.partial_strength
                      ? 'Keep typing the strength'
                      : 'No match in the catalogue')}
              </div>
              {suggestState === 'error' && <p className="px-4 py-4 text-sm text-muted">{errorMessage}</p>}
              {suggestState === 'done' && suggestions.length > 0 && (
                <ul id={listboxId} role="listbox" className="max-h-72 divide-y divide-line/70 overflow-y-auto">
                  {suggestions.map((m, idx) => (
                    <li key={m.id} id={`medicine-option-${idx}`} role="option" aria-selected={idx === highlighted}>
                      <button
                        type="button"
                        onMouseEnter={() => setHighlighted(idx)}
                        onClick={() => openMedicine(m.id)}
                        tabIndex={-1}
                        className={`flex w-full items-center justify-between gap-3 px-4 py-3 text-left transition-colors ${
                          idx === highlighted ? 'bg-accent-soft/70' : 'hover:bg-accent-soft/60'
                        }`}
                      >
                        <div>
                          <p className="text-sm font-bold text-ink">{m.brand_name}</p>
                          <p className="mt-0.5 text-xs font-medium text-accent-strong">{m.generic.name}</p>
                        </div>
                        <span className="shrink-0 text-right text-[11px] font-medium text-faint">{m.manufacturer}</span>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
              {suggestState === 'done' && suggestions.length === 0 && suggestMeta?.partial_strength && (
                <p className="px-4 py-5 text-center text-sm text-muted">
                  No catalogue strength starts with “{suggestMeta.partial_strength}” for this medicine yet. Keep
                  typing the full strength and unit (for example 40 mg).
                </p>
              )}
              {suggestState === 'done' && suggestions.length === 0 && !suggestMeta?.partial_strength && (
                <p className="px-4 py-5 text-center text-sm text-muted">
                  {suggestMeta?.suggestion
                    ? `Nothing found for “${query.trim()}”. Did you mean ${suggestMeta.suggestion.suggested}? Press Search to see the suggestion.`
                    : `Nothing found for “${query.trim()}”. Try a generic name or one of the sample searches below.`}
                </p>
              )}
            </div>
          )}

          {/* Quick Sample Chips */}
          <div className="mt-4 flex flex-wrap items-center justify-center gap-2">
            <span className="text-xs font-semibold text-muted">Try a sample search:</span>
            {QUICK_SEARCH_CHIPS.map((chip) => {
              const isSelected = results?.q?.toLowerCase() === chip.toLowerCase();
              return (
                <button
                  key={chip}
                  type="button"
                  aria-pressed={Boolean(isSelected)}
                  onClick={() => submitSearch(chip)}
                  className={`rounded-full px-3.5 py-1.5 text-xs font-semibold transition-all ${
                    isSelected
                      ? 'bg-primary text-on-primary shadow-sm'
                      : 'border border-line-strong bg-card text-ink-soft hover:border-accent hover:bg-accent-soft hover:text-accent-strong'
                  }`}
                >
                  {chip}
                </button>
              );
            })}
          </div>
        </div>

        {/* Result list */}
        {resultsState === 'error' && (
          <div
            role="alert"
            className="mx-auto mt-10 flex max-w-3xl items-start gap-3 rounded-2xl border border-danger-line bg-danger-soft px-5 py-4 text-sm text-danger"
          >
            <ServerCrash className="mt-0.5 h-5 w-5 shrink-0" />
            <span>{errorMessage}</span>
          </div>
        )}

        {(resultsState === 'loading' || resultsState === 'done') && (
          <div className="mt-10 rounded-3xl border border-line bg-card p-5 shadow-soft sm:p-6">
            <div className="flex flex-col justify-between gap-3 border-b border-line pb-4 sm:flex-row sm:items-center">
              <p className="text-sm font-semibold text-ink">
                {resultsState === 'loading' && 'Searching the catalogue…'}
                {resultsState === 'done' &&
                  `${results.pagination.total} ${results.mode === 'groups' ? 'comparison group' : 'brand record'}${
                    results.pagination.total === 1 ? '' : 's'
                  }${results.q ? ` for “${results.q}”` : ''}${results.category ? ` in ${results.category}` : ''}`}
              </p>
              <div className="flex gap-2" role="group" aria-label="Show results as">
                {[
                  ['brands', 'Brands'],
                  ['groups', 'Comparison groups'],
                ].map(([mode, label]) => (
                  <button
                    key={mode}
                    type="button"
                    aria-pressed={results?.mode === mode}
                    onClick={() => switchMode(mode)}
                    className={`rounded-xl px-3.5 py-1.5 text-xs font-semibold transition-all ${
                      results?.mode === mode
                        ? 'bg-primary text-on-primary shadow-sm'
                        : 'bg-subtle text-muted hover:bg-subtle-strong'
                    }`}
                  >
                    {label}
                  </button>
                ))}
              </div>
            </div>

            {resultsState === 'done' && (
              <QueryInterpretation interp={results.interpretation} onSearch={(text) => submitSearch(text)} />
            )}

            {resultsState === 'loading' && (
              <div className="flex items-center justify-center gap-2 p-8 text-sm text-muted">
                <Loader2 className="h-5 w-5 animate-spin text-accent" /> Loading…
              </div>
            )}

            {resultsState === 'done' && results.items.length === 0 && (
              <p className="p-8 text-center text-sm text-muted">No matching records in the catalogue.</p>
            )}

            {resultsState === 'done' && results.mode === 'brands' && results.items.length > 0 && (
              <ul className="divide-y divide-line/70">
                {results.items.map((m) => (
                  <li key={m.id}>
                    <button
                      type="button"
                      onClick={() => openMedicine(m.id)}
                      className={`flex w-full flex-col gap-1 px-2 py-3 text-left transition-colors hover:bg-accent-soft/50 sm:flex-row sm:items-center sm:justify-between ${
                        med?.id === m.id ? 'bg-accent-soft/40' : ''
                      }`}
                    >
                      <div>
                        <p className="text-sm font-bold text-ink">
                          {m.brand_name}
                          {m.name_match === 'exact_brand' && (
                            <span className="ml-2 rounded-full border border-accent-line bg-accent-soft px-2 py-0.5 align-middle text-[10px] font-semibold text-accent-strong">
                              Exact brand
                            </span>
                          )}
                          {m.name_match === 'related_brand' && (
                            <span className="ml-2 rounded-full border border-line-strong bg-subtle px-2 py-0.5 align-middle text-[10px] font-semibold text-ink-soft">
                              Related brand name
                            </span>
                          )}
                          {m.composition_match === 'combination' && (
                            <span className="ml-2 rounded-full border border-warn-line bg-warn-soft px-2 py-0.5 align-middle text-[10px] font-semibold text-warn">
                              Combination product
                            </span>
                          )}
                        </p>
                        <p className="text-xs text-accent-strong">{m.generic.name}</p>
                      </div>
                      <div className="shrink-0 text-left text-xs text-muted sm:text-right">
                        <p className="font-medium text-ink-soft">{m.manufacturer}</p>
                        <p>
                          {m.category} · Group {m.comparison_group_id}
                        </p>
                      </div>
                    </button>
                  </li>
                ))}
              </ul>
            )}

            {resultsState === 'done' && results.mode === 'groups' && results.items.length > 0 && (
              <ul className="grid gap-3 pt-4 md:grid-cols-2">
                {results.items.map((g) => (
                  <li key={g.id}>
                    <button
                      type="button"
                      onClick={() => openGroup(g.id)}
                      className={`h-full w-full rounded-2xl border p-4 text-left transition-colors hover:border-accent hover:bg-accent-soft/40 ${
                        group?.id === g.id ? 'border-accent' : 'border-line'
                      }`}
                    >
                      <p className="text-[11px] font-semibold uppercase tracking-wider text-faint">
                        {g.id} · {g.category}
                      </p>
                      <p className="mt-1 text-sm font-bold text-ink">{g.generic.name}</p>
                      <p className="mt-2 text-xs text-muted">
                        {g.brands.map((b) => b.product_name).join(' · ')}
                      </p>
                    </button>
                  </li>
                ))}
              </ul>
            )}

            {resultsState === 'done' && (
              <Pager
                label="Search results pages"
                pagination={results.pagination}
                onPage={(page) => runSearch({ q: results.q, cat: results.category, mode: results.mode, page })}
              />
            )}
          </div>
        )}

        {/* Detail area */}
        <div ref={detailRef} className="scroll-mt-24">
          {detailState === 'error' && (
            <div
              role="alert"
              className="mx-auto mt-10 flex max-w-3xl items-start gap-3 rounded-2xl border border-danger-line bg-danger-soft px-5 py-4 text-sm text-danger"
            >
              <ServerCrash className="mt-0.5 h-5 w-5 shrink-0" />
              <span>{errorMessage}</span>
            </div>
          )}

          {detailState === 'loading' && (
            <div className="mt-10 flex items-center justify-center gap-2 rounded-3xl border border-line bg-card p-10 text-sm font-medium text-muted shadow-soft">
              <Loader2 className="h-5 w-5 animate-spin text-accent" />
              Loading catalogue record…
            </div>
          )}

          {detailState === 'idle' && resultsState === 'idle' && (
            <div className="mt-10 rounded-3xl border border-dashed border-line-strong bg-card/60 p-10 text-center">
              <Pill className="mx-auto h-8 w-8 text-accent" />
              <p className="mt-3 font-display text-lg font-bold text-ink">Search for a medicine to get started</p>
              <p className="mt-1 text-sm text-muted">
                Its generic formulation, manufacturer and source details will appear here, followed
                by the comparison group of brands that share its C-DAC Generic Identifier.
              </p>
            </div>
          )}

          {detailState === 'done' && med && (
            <div className="mt-10 rounded-3xl border border-line bg-card p-6 shadow-soft sm:p-7">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1.5 rounded-full bg-accent-soft px-3 py-1 text-xs font-bold text-accent-strong">
                  <FlaskConical className="h-3.5 w-3.5 text-accent" />
                  {orNotAvailable(med.generic.dose_form_names)}
                </span>
                <CategoryBadge category={med.category} />
                <LicenceBadge status={med.license_status} />
                <CatalogueBadge />
              </div>

              <h3 className="mt-3 font-display text-2xl font-bold text-ink">{med.brand_name}</h3>
              <p className="mt-1 flex items-center gap-1.5 text-sm text-muted">
                <Building2 className="h-4 w-4 text-faint" />
                Manufacturer / supplier: {med.manufacturer}
                {med.supplier.country ? ` (${med.supplier.country})` : ''}
              </p>

              <dl className="mt-5 grid grid-cols-1 gap-x-6 gap-y-3 text-sm sm:grid-cols-2 lg:grid-cols-3">
                <Field label="Product">{med.product_name}</Field>
                <Field label="Generic formulation">{med.generic.name}</Field>
                <Field label="Route code(s) (source)">
                  <span className="font-mono">{splitCodes(med.generic.route_of_administration_codes)}</span>
                </Field>
                <Field label="Substance IDs">
                  <span className="font-mono">{splitCodes(med.generic.substance_identifiers)}</span>
                </Field>
                <Field label="C-DAC Brand ID">
                  <span className="font-mono">{med.id}</span>
                </Field>
                <Field label="Brand record last updated (source)">{formatSourceDate(med.source_last_updated_on)}</Field>
                <Field label="Licence number">{orNotAvailable(med.license_number)}</Field>
                <Field label="Generic source regulatory field">{orNotAvailable(med.generic.source_regulatory)}</Field>
                <Field label="Data source">{med.data_source}</Field>
              </dl>
              <p className="mt-4 text-xs text-warn">
                Licence status is {med.license_status} in the source data, so this record is not shown as
                regulator-verified or approved. No price, MRP, pack size or availability is in the source.
              </p>

              <ClinicalText generic={med.generic} />
            </div>
          )}

          {detailState === 'done' && group && (
            <ComparisonGroupPanel group={group} activeId={med?.id} onOpenMedicine={openMedicine} />
          )}

          {detailState === 'done' && med && !group && (
            <p className="mt-6 text-center text-sm text-muted">This brand is not part of a comparison group.</p>
          )}
        </div>
      </div>
    </section>
  );
}
