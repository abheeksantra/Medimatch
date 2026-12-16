import React, { useState, useRef, useEffect } from 'react';
import {
  UploadCloud,
  FileImage,
  Sparkles,
  CheckCircle2,
  ArrowRight,
  ScanLine,
  ShieldAlert,
  RotateCcw,
  FlaskConical,
  Loader2,
  AlertTriangle,
  PencilLine,
  Search,
  X,
  Languages,
} from 'lucide-react';
import { matchPrescriptionText } from '../services/api';
import { createSamplePrescriptionImage } from '../lib/samplePrescription';
import { ocrLinesFromResult } from '../lib/ocrPayload';

const ACCEPTED_TYPES = ['image/jpeg', 'image/png', 'image/webp', 'image/bmp'];
const MAX_FILE_MB = 10;

const OCR_LANGUAGES = [
  { value: 'eng', label: 'English' },
  { value: 'eng+hin', label: 'English + Hindi (experimental)' },
];

const OCR_STEPS = [
  { key: 'engine', label: 'Loading OCR engine' },
  { key: 'language', label: 'Loading language data' },
  { key: 'recognize', label: 'Reading text from the image' },
];

// Map Tesseract.js logger statuses onto our three visible steps
// Pixel height of the image, used by the backend to find header/footer bands
function imageHeight(input) {
  return new Promise((resolve) => {
    const img = new Image();
    const url = typeof input === 'string' ? input : URL.createObjectURL(input);
    img.onload = () => {
      if (url !== input) URL.revokeObjectURL(url);
      resolve(img.naturalHeight || null);
    };
    img.onerror = () => resolve(null);
    img.src = url;
  });
}

const CATEGORY_STYLES = {
  exact: 'border-accent-line bg-accent-soft text-accent-strong',
  uncertain: 'border-warn-line bg-warn-soft text-warn',
  no_match: 'border-line-strong bg-subtle text-ink-soft',
};

function stepFromStatus(status = '') {
  if (status.includes('recognizing')) return 2;
  if (status.includes('language') || status.includes('traineddata')) return 1;
  return 0;
}

export default function PrescriptionUploadSection({ onCompareMedicine }) {
  const [image, setImage] = useState(null); // { name, sizeKb, previewUrl, input, isSample }
  const [language, setLanguage] = useState('eng');
  const [isDragging, setIsDragging] = useState(false);

  const [stage, setStage] = useState('idle'); // idle | ocr | review | matching | results | error
  const [ocrStep, setOcrStep] = useState(0);
  const [ocrProgress, setOcrProgress] = useState(0);
  const [ocrText, setOcrText] = useState('');
  const [ocrConfidence, setOcrConfidence] = useState(null);
  const [ocrLines, setOcrLines] = useState([]); // per-line text, confidence and box from OCR
  const [pageHeight, setPageHeight] = useState(null);
  const [results, setResults] = useState(null); // { lines, ignored_lines, disclaimer }
  const [errorMessage, setErrorMessage] = useState('');

  const fileInputRef = useRef(null);
  const workerRef = useRef(null);
  const runIdRef = useRef(0);

  // Revoke object URLs and stop OCR on unmount
  useEffect(() => {
    return () => {
      if (image?.previewUrl?.startsWith('blob:')) URL.revokeObjectURL(image.previewUrl);
    };
  }, [image]);
  useEffect(() => () => workerRef.current?.terminate(), []);

  const stopOcr = async () => {
    runIdRef.current += 1;
    const worker = workerRef.current;
    workerRef.current = null;
    if (worker) await worker.terminate().catch(() => {});
  };

  const runOcr = async (input) => {
    await stopOcr();
    const runId = runIdRef.current;
    setStage('ocr');
    setOcrStep(0);
    setOcrProgress(0);
    setErrorMessage('');
    setResults(null);

    try {
      const { createWorker } = await import('tesseract.js'); // loaded only when needed
      const worker = await createWorker(language, 1, {
        logger: (m) => {
          if (runIdRef.current !== runId) return;
          setOcrStep(stepFromStatus(m.status));
          if (m.status === 'recognizing text') setOcrProgress(m.progress || 0);
        },
      });
      if (runIdRef.current !== runId) {
        worker.terminate();
        return;
      }
      workerRef.current = worker;
      const [{ data }, height] = await Promise.all([
        worker.recognize(input, {}, { blocks: true }),
        imageHeight(input),
      ]);
      await worker.terminate();
      workerRef.current = null;
      if (runIdRef.current !== runId) return;

      setOcrLines(ocrLinesFromResult(data));
      setPageHeight(height);

      const text = (data.text || '').trim();
      setOcrText(text);
      setOcrConfidence(Number.isFinite(data.confidence) ? Math.round(data.confidence) : null);
      setStage('review');
      if (!text) {
        setErrorMessage('No text was detected. Try a clearer, well-lit photo, or type the medicine names below.');
      }
    } catch (err) {
      if (runIdRef.current !== runId) return;
      console.error(err);
      setErrorMessage(
        'OCR could not run. The first scan downloads the OCR engine and language data, so check your internet connection and try again.'
      );
      setStage('error');
    }
  };

  const setNewImage = (next) => {
    if (image?.previewUrl?.startsWith('blob:')) URL.revokeObjectURL(image.previewUrl);
    setImage(next);
    setOcrText('');
    setOcrLines([]);
    setPageHeight(null);
    setOcrConfidence(null);
  };

  const handleFileSelected = (file) => {
    if (!file) return;
    if (file.type === 'application/pdf') {
      setErrorMessage('PDF files are not supported. Please upload a photo or screenshot (JPG, PNG or WEBP).');
      setStage('error');
      return;
    }
    if (!ACCEPTED_TYPES.includes(file.type)) {
      setErrorMessage('Unsupported file type. Please upload a JPG, PNG, WEBP or BMP image.');
      setStage('error');
      return;
    }
    if (file.size > MAX_FILE_MB * 1024 * 1024) {
      setErrorMessage(`This image is larger than ${MAX_FILE_MB} MB. Please upload a smaller photo.`);
      setStage('error');
      return;
    }
    const previewUrl = URL.createObjectURL(file);
    setNewImage({
      name: file.name,
      sizeKb: Math.max(1, Math.round(file.size / 1024)),
      previewUrl,
      input: file,
      isSample: false,
    });
    runOcr(file);
  };

  const handleUseSample = () => {
    const dataUrl = createSamplePrescriptionImage();
    setNewImage({ name: 'sample-prescription.png', sizeKb: null, previewUrl: dataUrl, input: dataUrl, isSample: true });
    runOcr(dataUrl);
  };

  const handleTypeManually = async () => {
    await stopOcr();
    setErrorMessage('');
    setOcrConfidence(null);
    setStage('review');
  };

  const handleReset = async () => {
    await stopOcr();
    setNewImage(null);
    setResults(null);
    setErrorMessage('');
    setStage('idle');
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  const handleFindMedicines = async () => {
    if (!ocrText.trim()) return;
    setStage('matching');
    setErrorMessage('');
    try {
      const data = await matchPrescriptionText(ocrText, { ocrLines, pageHeight });
      setResults(data);
      setStage('results');
    } catch (err) {
      setErrorMessage(err.message);
      setStage('review');
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setIsDragging(false);
    handleFileSelected(e.dataTransfer.files?.[0]);
  };

  const resultLines = results?.lines || [];
  const exactCount = resultLines.filter((line) => line.status === 'exact').length;
  const confirmCount = resultLines.filter((line) => line.status === 'uncertain').length;
  const noMatchCount = resultLines.filter((line) => line.status === 'no_match').length;

  return (
    <section id="upload-rx" className="bg-canvas py-16 sm:py-24">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        {/* Section Header */}
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
          <div className="max-w-2xl">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-accent-line bg-accent-soft px-3.5 py-1 text-xs font-semibold uppercase tracking-wider text-accent-strong">
              <ScanLine className="h-3.5 w-3.5 text-accent" />
              Prescription Scanner
            </span>
            <h2 className="mt-4 font-display text-3xl font-extrabold tracking-tight text-ink sm:text-4xl">
              Upload a prescription to read the medicine names
            </h2>
            <p className="mt-3 text-base text-muted">
              Text is read from your image with OCR, directly in your browser. You can correct the
              text before looking up the medicines.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleUseSample}
              disabled={stage === 'ocr'}
              className="rounded-xl bg-primary px-3.5 py-2 text-xs font-semibold text-on-primary shadow-sm transition-all hover:bg-primary-hover disabled:opacity-50"
            >
              Try a sample prescription
            </button>
            <button
              type="button"
              onClick={handleTypeManually}
              className="rounded-xl border border-line-strong bg-card px-3.5 py-2 text-xs font-semibold text-ink-soft transition-all hover:border-accent hover:bg-accent-soft hover:text-accent-strong"
            >
              Type medicine names instead
            </button>
          </div>
        </div>

        {/* Main Split Workbench */}
        <div className="mt-10 grid gap-8 lg:grid-cols-12">
          {/* Left Panel: Upload Dropzone + Preview */}
          <div className="flex flex-col gap-5 lg:col-span-5">
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setIsDragging(true);
              }}
              onDragLeave={(e) => {
                if (!e.currentTarget.contains(e.relatedTarget)) setIsDragging(false);
              }}
              onDrop={handleDrop}
              onClick={() => fileInputRef.current?.click()}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') {
                  e.preventDefault();
                  fileInputRef.current?.click();
                }
              }}
              aria-label="Upload prescription image"
              className={`group cursor-pointer rounded-3xl border-2 border-dashed p-6 text-center transition-all focus:outline-none focus-visible:ring-4 focus-visible:ring-accent/20 ${
                isDragging
                  ? 'border-accent bg-accent-soft/70 shadow-teal-glow'
                  : 'border-line-strong bg-subtle/40 hover:border-accent hover:bg-accent-soft/30'
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept={ACCEPTED_TYPES.join(',')}
                className="hidden"
                onChange={(e) => handleFileSelected(e.target.files?.[0])}
              />
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-primary text-primary-icon shadow-sm transition-transform duration-300 group-hover:scale-105">
                <UploadCloud className="h-6 w-6" />
              </div>
              <p className="mt-3.5 font-display text-sm font-bold text-ink">
                Drop prescription image here, or{' '}
                <span className="text-accent underline decoration-accent underline-offset-2">
                  browse files
                </span>
              </p>
              <p className="mt-1 text-xs text-muted">
                JPG, PNG, WEBP or BMP · up to {MAX_FILE_MB} MB · processed in your browser
              </p>
            </div>

            <label className="flex items-center gap-2 rounded-2xl border border-line bg-card px-4 py-2.5 text-xs text-muted">
              <Languages className="h-4 w-4 text-accent" aria-hidden="true" />
              <span className="font-semibold">OCR language</span>
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                disabled={stage === 'ocr'}
                className="ml-auto rounded-lg border border-line-strong bg-card px-2 py-1 text-xs font-semibold text-ink-soft focus:border-accent focus:outline-none"
              >
                {OCR_LANGUAGES.map((l) => (
                  <option key={l.value} value={l.value}>
                    {l.label}
                  </option>
                ))}
              </select>
            </label>

            {/* Document Preview Card */}
            <div className="relative overflow-hidden rounded-3xl border border-line bg-card p-5 shadow-elevated">
              {stage === 'ocr' && (
                <div className="pointer-events-none absolute inset-0 z-20 bg-primary/10 backdrop-blur-[1px]">
                  <div className="animate-scan-line absolute left-0 right-0 h-1 bg-gradient-to-r from-transparent via-accent to-transparent shadow-[0_0_18px_rgba(20,184,166,0.9)] motion-reduce:hidden" />
                </div>
              )}

              <div className="mb-3 flex items-center justify-between">
                <div className="flex min-w-0 items-center gap-2 text-xs font-semibold text-muted">
                  <FileImage className="h-4 w-4 shrink-0 text-accent" />
                  <span className="truncate">{image ? image.name : 'No prescription selected'}</span>
                </div>
                {(image || stage !== 'idle') && (
                  <button
                    type="button"
                    onClick={handleReset}
                    className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-semibold text-muted hover:bg-subtle hover:text-ink-soft"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    <span>Reset</span>
                  </button>
                )}
              </div>

              {image ? (
                <div className="relative overflow-hidden rounded-2xl border border-line bg-subtle">
                  <img
                    src={image.previewUrl}
                    alt={image.isSample ? 'Generated sample prescription' : 'Uploaded prescription preview'}
                    className="max-h-80 w-full bg-card object-contain"
                  />
                  <span className="absolute bottom-2.5 right-2.5 rounded-full bg-primary/85 px-2.5 py-1 text-[11px] font-semibold text-primary-icon backdrop-blur-sm">
                    {image.isSample ? 'Generated sample image' : `${image.sizeKb} KB · Local only`}
                  </span>
                </div>
              ) : (
                <div className="flex flex-col items-center justify-center rounded-2xl border border-line bg-subtle/70 px-6 py-12 text-center">
                  <FileImage className="h-10 w-10 text-faint" />
                  <p className="mt-2 text-sm font-semibold text-ink-soft">Your image will appear here</p>
                  <p className="mt-1 text-xs text-muted">
                    For best results use a flat, well-lit photo of a printed or clearly written
                    prescription.
                  </p>
                </div>
              )}
            </div>
          </div>

          {/* Right Panel */}
          <div
            className="flex flex-col justify-between rounded-3xl border border-line bg-subtle/40 p-6 shadow-soft lg:col-span-7 sm:p-8"
            aria-live="polite"
          >
            {stage === 'idle' && (
              <div className="py-6">
                <h3 className="font-display text-xl font-bold text-ink">How the scanner works</h3>
                <ol className="mt-5 space-y-3">
                  {[
                    ['Upload a prescription image', 'Or use the generated sample prescription to try it out.'],
                    ['Review the extracted text', 'OCR can misread handwriting. Correct any mistakes before searching.'],
                    ['Look up medicines', 'Each line is compared with medicine names in the dataset. You confirm which one is correct.'],
                  ].map(([title, detail], idx) => (
                    <li key={title} className="flex gap-3 rounded-2xl border border-line bg-card px-4 py-3">
                      <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-primary font-mono text-xs font-bold text-primary-icon">
                        {idx + 1}
                      </span>
                      <div>
                        <p className="text-sm font-bold text-ink">{title}</p>
                        <p className="text-xs text-muted">{detail}</p>
                      </div>
                    </li>
                  ))}
                </ol>
              </div>
            )}

            {stage === 'ocr' && (
              <div className="flex h-full flex-col justify-center py-10">
                <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-primary text-primary-icon shadow-elevated">
                  <Sparkles className="h-7 w-7 animate-pulse" />
                </div>
                <h3 className="mt-5 text-center font-display text-xl font-bold text-ink">
                  Reading prescription text…
                </h3>
                <p className="mt-1 text-center text-sm text-muted">
                  The first scan downloads the OCR engine and may take a little longer.
                </p>

                <div className="mx-auto mt-7 w-full max-w-md space-y-3">
                  {OCR_STEPS.map((step, idx) => {
                    const completed = idx < ocrStep;
                    const current = idx === ocrStep;
                    return (
                      <div
                        key={step.key}
                        className={`rounded-2xl border px-4 py-3 text-xs font-semibold transition-all ${
                          completed
                            ? 'border-accent-line bg-accent-soft text-accent-strong'
                            : current
                              ? 'border-line-strong bg-card text-ink shadow-sm'
                              : 'border-line bg-card/50 text-faint'
                        }`}
                      >
                        <div className="flex items-center gap-3">
                          {current ? (
                            <Loader2 className="h-4 w-4 shrink-0 animate-spin text-ink-soft" />
                          ) : (
                            <CheckCircle2 className={`h-4 w-4 shrink-0 ${completed ? 'text-accent' : 'text-faint'}`} />
                          )}
                          <span>{step.label}</span>
                          {step.key === 'recognize' && current && (
                            <span className="ml-auto font-mono">{Math.round(ocrProgress * 100)}%</span>
                          )}
                        </div>
                        {step.key === 'recognize' && current && (
                          <div
                            className="mt-2 h-1.5 overflow-hidden rounded-full bg-subtle-strong"
                            role="progressbar"
                            aria-valuemin={0}
                            aria-valuemax={100}
                            aria-valuenow={Math.round(ocrProgress * 100)}
                            aria-label="OCR progress"
                          >
                            <div
                              className="h-full rounded-full bg-accent transition-all"
                              style={{ width: `${Math.round(ocrProgress * 100)}%` }}
                            />
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>

                <button
                  type="button"
                  onClick={handleReset}
                  className="mx-auto mt-6 inline-flex items-center gap-1.5 rounded-xl border border-line-strong bg-card px-4 py-2 text-xs font-semibold text-ink-soft hover:bg-subtle"
                >
                  <X className="h-3.5 w-3.5" />
                  Cancel
                </button>
              </div>
            )}

            {(stage === 'review' || stage === 'matching') && (
              <div>
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-4">
                  <div>
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-faint">
                      Step 2 · Review text
                    </span>
                    <h3 className="mt-1 font-display text-xl font-bold text-ink">
                      {image ? 'Extracted text' : 'Enter prescription text'}
                    </h3>
                  </div>
                  {ocrConfidence !== null && (
                    <div className="text-right">
                      <span className="text-[11px] font-semibold uppercase tracking-wider text-faint">
                        OCR read confidence
                      </span>
                      <p className="text-sm font-bold text-ink-soft">{ocrConfidence}%</p>
                    </div>
                  )}
                </div>

                {ocrConfidence !== null && (
                  <p className="mt-3 text-xs text-muted">
                    OCR read confidence is the OCR engine&apos;s estimate of how clearly it read the
                    characters. It does not tell you whether a medicine was identified correctly.
                  </p>
                )}

                {errorMessage && (
                  <div role="alert" className="mt-4 flex items-start gap-2.5 rounded-2xl border border-warn-line bg-warn-soft px-4 py-3 text-xs text-warn">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warn-icon" />
                    <span>{errorMessage}</span>
                  </div>
                )}

                <label htmlFor="ocr-text" className="mt-4 flex items-center gap-1.5 text-xs font-semibold text-muted">
                  <PencilLine className="h-3.5 w-3.5 text-accent" />
                  Correct any OCR mistakes. One medicine per line works best.
                </label>
                <textarea
                  id="ocr-text"
                  value={ocrText}
                  onChange={(e) => setOcrText(e.target.value)}
                  rows={9}
                  placeholder={'e.g.\nTab. Dolo 650 - 1 tab TDS\nTab. Pan 40 - 1 OD'}
                  className="mt-2 w-full rounded-2xl border border-line-strong bg-card p-4 font-mono text-xs leading-relaxed text-ink placeholder:text-faint focus:border-accent focus:outline-none focus:ring-4 focus:ring-accent/10"
                />

                <div className="mt-4 flex flex-wrap items-center gap-3">
                  <button
                    type="button"
                    onClick={handleFindMedicines}
                    disabled={!ocrText.trim() || stage === 'matching'}
                    className="inline-flex items-center gap-2 rounded-xl bg-primary px-5 py-2.5 text-sm font-semibold text-on-primary transition-all hover:bg-accent disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {stage === 'matching' ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Search className="h-4 w-4 text-primary-icon" />
                    )}
                    {stage === 'matching' ? 'Looking up medicines…' : 'Find medicines in dataset'}
                  </button>
                  {image && (
                    <button
                      type="button"
                      onClick={() => runOcr(image.input)}
                      className="text-xs font-semibold text-muted underline-offset-2 hover:text-ink-soft hover:underline"
                    >
                      Run OCR again
                    </button>
                  )}
                </div>
              </div>
            )}

            {stage === 'results' && results && (
              <div>
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line pb-4">
                  <div>
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-faint">
                      Step 3 · Catalogue matches
                    </span>
                    <h3 className="mt-1 font-display text-xl font-bold text-ink">
                      {resultLines.length} medicine line{resultLines.length === 1 ? '' : 's'} found ·{' '}
                      {exactCount} exact · {confirmCount} need{confirmCount === 1 ? 's' : ''} review · {noMatchCount} no match
                    </h3>
                  </div>
                  <button
                    type="button"
                    onClick={() => setStage('review')}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-line-strong bg-card px-3 py-1.5 text-xs font-semibold text-ink-soft hover:bg-subtle"
                  >
                    <PencilLine className="h-3.5 w-3.5" />
                    Edit text
                  </button>
                </div>

                <div className="mt-3 flex items-start gap-2.5 rounded-2xl border border-warn-line bg-warn-soft px-4 py-3 text-xs text-warn">
                  <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-warn-icon" />
                  <span>{results.disclaimer}</span>
                </div>

                {resultLines.length === 0 ? (
                  <div className="mt-5 rounded-2xl border border-dashed border-line-strong bg-card p-6 text-center text-sm text-muted">
                    No medicine lines were recognised. Check the text for OCR mistakes, or try a
                    clearer image.
                  </div>
                ) : (
                  <div className="mt-5 space-y-4">
                    {resultLines.map((line, idx) => (
                      <ResultLine key={`${line.text}-${idx}`} line={line} onCompareMedicine={onCompareMedicine} />
                    ))}
                  </div>
                )}

                {results.ignored_lines.length > 0 && (
                  <details className="mt-5 rounded-2xl border border-line bg-card px-4 py-3 text-xs text-muted">
                    <summary className="cursor-pointer font-semibold text-ink-soft">
                      {results.ignored_lines.length} line{results.ignored_lines.length === 1 ? '' : 's'} ignored
                      (not medicine lines)
                    </summary>
                    <ul className="mt-2 space-y-1">
                      {results.ignored_lines.map((item, idx) => (
                        <li key={`${item.text}-${idx}`} className="flex flex-wrap gap-x-2">
                          <span className="font-mono text-ink-soft">{item.text}</span>
                          <span className="text-faint">— {item.reason}</span>
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
              </div>
            )}

            {stage === 'error' && (
              <div className="flex h-full flex-col items-center justify-center py-10 text-center" role="alert">
                <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-danger-soft text-danger">
                  <AlertTriangle className="h-6 w-6" />
                </div>
                <h3 className="mt-4 font-display text-lg font-bold text-ink">Something went wrong</h3>
                <p className="mt-1 max-w-md text-sm text-muted">{errorMessage}</p>
                <div className="mt-5 flex gap-2">
                  {image && (
                    <button
                      type="button"
                      onClick={() => runOcr(image.input)}
                      className="rounded-xl bg-primary px-4 py-2 text-xs font-semibold text-on-primary hover:bg-accent"
                    >
                      Try again
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={handleReset}
                    className="rounded-xl border border-line-strong bg-card px-4 py-2 text-xs font-semibold text-ink-soft hover:bg-subtle"
                  >
                    Start over
                  </button>
                </div>
              </div>
            )}

            {/* Safety Reminder Footer */}
            <div className="mt-6 flex items-start gap-2.5 rounded-2xl border border-line bg-card px-4 py-3 text-xs text-muted">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-accent" />
              <span>
                OCR can misread prescriptions, especially handwriting. Always confirm medicine
                names with your doctor or pharmacist. Images are processed in your browser; only
                the text is sent to the MediMatch backend for lookup.
              </span>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}

function ParsedField({ label, value, note }) {
  if (!value) return null;
  return (
    <div>
      <dt className="text-[10px] font-semibold uppercase tracking-wider text-faint">{label}</dt>
      <dd className="text-xs font-medium text-ink-soft">
        {value}
        {note && <span className="ml-1 text-[11px] font-normal text-faint">({note})</span>}
      </dd>
    </div>
  );
}

// Name to show for an ingredient: the identified ingredient when OCR text was
// corrected, otherwise the name as read. The raw reading stays in `ing.name`.
const ingredientLabel = (ing) => ing.display_name || ing.name;

function ingredientNote(ing) {
  const notes = [];
  if (ing.ocr_corrected_from && ingredientLabel(ing) !== ing.name) notes.push(`OCR read: ${ing.name}`);
  if (ing.alias_note) notes.push(ing.alias_note);
  return notes.join(' · ') || null;
}

// Short line status shown in the results. The status itself comes from the
// backend and is never changed here: "uncertain" always shows as Needs review.
const STATUS_BADGES = {
  exact: 'Exact match',
  uncertain: 'Needs review',
  no_match: 'No match',
};

// Where the line's text came from: OCR as read, OCR text edited by the user, or typed.
const LINE_SOURCE_BADGES = {
  edited: {
    label: 'Manually corrected',
    title: 'This line was edited after OCR. It is your text, not the OCR reading, and has no OCR confidence.',
  },
  typed: {
    label: 'Typed by you',
    title: 'This line was typed, not read from an image.',
  },
};

function ResultLine({ line, onCompareMedicine }) {
  const { parsed } = line;
  const sourceBadge = LINE_SOURCE_BADGES[line.source];
  return (
    <div className="rounded-2xl border border-line bg-card p-5 shadow-soft">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="font-mono text-xs text-muted">
          <span className="font-sans font-semibold text-faint">Prescription line: </span>
          {line.text}
        </p>
        <div className="flex flex-wrap items-center gap-1.5">
          {sourceBadge && (
            <span
              title={sourceBadge.title}
              className="inline-flex items-center gap-1 rounded-full border border-line-strong bg-subtle px-2.5 py-0.5 text-[11px] font-semibold text-ink-soft"
            >
              <PencilLine className="h-3 w-3" />
              {sourceBadge.label}
            </span>
          )}
          <span
            title={[line.status_label, ...(line.review_reasons || [])].join('\n')}
            className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${CATEGORY_STYLES[line.status] || CATEGORY_STYLES.no_match}`}
          >
            {STATUS_BADGES[line.status] || STATUS_BADGES.no_match}
          </span>
          {line.status === 'exact' && line.review_required && (
            <span
              title={line.review_reasons.join('\n')}
              className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${CATEGORY_STYLES.uncertain}`}
            >
              Needs review
            </span>
          )}
        </div>
      </div>

      <dl className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 rounded-xl bg-subtle px-4 py-3 sm:grid-cols-3">
        <ParsedField label="Brand written" value={parsed.brand} />
        {parsed.ingredients.map((ing, i) => (
          <ParsedField
            key={`${ing.canonical_name}-${i}`}
            label={parsed.ingredients.length > 1 ? `Ingredient ${i + 1}` : 'Ingredient'}
            value={`${ingredientLabel(ing)}${ing.strength ? ` ${ing.strength}` : ''}`}
            note={ingredientNote(ing)}
          />
        ))}
        {parsed.ingredients.some((ing) => ing.possible_strengths?.length) && (
          <div className="col-span-2 sm:col-span-3">
            <dt className="text-[10px] font-semibold uppercase tracking-wider text-faint">Possible catalogue strengths — not confirmed</dt>
            <dd className="text-xs font-medium text-warn">
              {parsed.ingredients.map((ing) => ing.possible_strengths?.length
                ? `${ingredientLabel(ing)}: ${ing.possible_strengths.join(', ')}` : null).filter(Boolean).join(' · ')}
            </dd>
          </div>
        )}
        <ParsedField label="Dosage form" value={parsed.dosage_form} />
        <ParsedField label="Route" value={parsed.route} note={parsed.route_source} />
        <ParsedField label="Release" value={parsed.release} />
      </dl>
      {parsed.brand_note && <p className="mt-2 text-[11px] text-faint">{parsed.brand_note}</p>}

      {line.groups.length === 0 ? (
        <p className="mt-3 text-xs text-muted">
          No catalogue match. If OCR misread this line, correct it with Edit text.
          {line.excluded_non_exact > 0 &&
            ` ${line.excluded_non_exact} record(s) with a different strength, ingredient set or formulation were not shown.`}
        </p>
      ) : (
        <div className="mt-4 space-y-4">
          {line.groups.map((group) => (
            <div key={group.category}>
              <div className="flex flex-wrap items-baseline gap-2">
                <span
                  className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${CATEGORY_STYLES[group.category]}`}
                >
                  {group.label}
                </span>
                <span className="text-[11px] text-faint">
                  {group.candidates.length < group.total
                    ? `showing ${group.candidates.length} of ${group.total}`
                    : `${group.total} record${group.total === 1 ? '' : 's'}`}
                </span>
              </div>
              <p className="mt-1 text-[11px] text-muted">{group.help}</p>
              <ul className="mt-2 space-y-2">
                {group.candidates.map((cand) => {
                  const m = cand.medicine;
                  return (
                    <li
                      key={m.id}
                      className="flex flex-col justify-between gap-3 rounded-xl border border-line px-4 py-3 transition-colors hover:border-accent sm:flex-row sm:items-center"
                    >
                      <div>
                        <p className="font-display text-base font-bold text-ink">{m.product_name}</p>
                        <p className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-ink-soft">
                          <FlaskConical className="h-3.5 w-3.5 text-accent" />
                          {cand.catalogue_formulation}
                        </p>
                        <p className="text-[11px] text-muted">{m.manufacturer}</p>
                      </div>
                      <button
                        type="button"
                        onClick={() => onCompareMedicine(m.id)}
                        className="inline-flex shrink-0 items-center gap-1.5 self-start rounded-xl bg-primary px-4 py-2.5 text-xs font-semibold text-on-primary transition-all hover:bg-accent sm:self-center"
                      >
                        <span>View details & group</span>
                        <ArrowRight className="h-3.5 w-3.5" />
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
