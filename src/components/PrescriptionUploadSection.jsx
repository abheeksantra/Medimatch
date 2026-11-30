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
  const [results, setResults] = useState([]);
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
    setResults([]);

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
      const { data } = await worker.recognize(input);
      await worker.terminate();
      workerRef.current = null;
      if (runIdRef.current !== runId) return;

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
    setOcrConfidence(null);
  };

  const handleFileSelected = (file) => {
    if (!file) return;
    if (file.type === 'application/pdf') {
      setErrorMessage('PDF files are not supported in this demo. Please upload a photo or screenshot (JPG, PNG or WEBP).');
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
    setResults([]);
    setErrorMessage('');
    setStage('idle');
    if (fileInputRef.current) fileInputRef.current.value = '';
  };

  const handleFindMedicines = async () => {
    if (!ocrText.trim()) return;
    setStage('matching');
    setErrorMessage('');
    try {
      const data = await matchPrescriptionText(ocrText);
      setResults(data.lines);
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

  const foundCount = results.filter((line) => line.matches.length > 0).length;

  return (
    <section id="upload-rx" className="bg-white py-16 sm:py-24">
      <div className="mx-auto max-w-7xl px-4 sm:px-6 lg:px-8">
        {/* Section Header */}
        <div className="flex flex-col justify-between gap-6 lg:flex-row lg:items-end">
          <div className="max-w-2xl">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-teal-200 bg-teal-50 px-3.5 py-1 text-xs font-semibold uppercase tracking-wider text-teal-800">
              <ScanLine className="h-3.5 w-3.5 text-teal-600" />
              Prescription Scanner
            </span>
            <h2 className="mt-4 font-display text-3xl font-extrabold tracking-tight text-navy-900 sm:text-4xl">
              Upload a prescription to read the medicine names
            </h2>
            <p className="mt-3 text-base text-navy-600">
              Text is read from your image with OCR, directly in your browser. You can correct the
              text before looking up the medicines.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleUseSample}
              disabled={stage === 'ocr'}
              className="rounded-xl bg-navy-900 px-3.5 py-2 text-xs font-semibold text-white shadow-sm transition-all hover:bg-navy-800 disabled:opacity-50"
            >
              Try a sample prescription
            </button>
            <button
              type="button"
              onClick={handleTypeManually}
              className="rounded-xl border border-navy-200 bg-white px-3.5 py-2 text-xs font-semibold text-navy-700 transition-all hover:border-teal-400 hover:bg-teal-50 hover:text-teal-800"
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
              className={`group cursor-pointer rounded-3xl border-2 border-dashed p-6 text-center transition-all focus:outline-none focus-visible:ring-4 focus-visible:ring-teal-500/20 ${
                isDragging
                  ? 'border-teal-500 bg-teal-50/70 shadow-teal-glow'
                  : 'border-navy-200 bg-navy-50/40 hover:border-teal-400 hover:bg-teal-50/30'
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept={ACCEPTED_TYPES.join(',')}
                className="hidden"
                onChange={(e) => handleFileSelected(e.target.files?.[0])}
              />
              <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-navy-900 text-teal-400 shadow-sm transition-transform duration-300 group-hover:scale-105">
                <UploadCloud className="h-6 w-6" />
              </div>
              <p className="mt-3.5 font-display text-sm font-bold text-navy-900">
                Drop prescription image here, or{' '}
                <span className="text-teal-600 underline decoration-teal-300 underline-offset-2">
                  browse files
                </span>
              </p>
              <p className="mt-1 text-xs text-navy-500">
                JPG, PNG, WEBP or BMP · up to {MAX_FILE_MB} MB · processed in your browser
              </p>
            </div>

            <label className="flex items-center gap-2 rounded-2xl border border-navy-100 bg-white px-4 py-2.5 text-xs text-navy-600">
              <Languages className="h-4 w-4 text-teal-600" aria-hidden="true" />
              <span className="font-semibold">OCR language</span>
              <select
                value={language}
                onChange={(e) => setLanguage(e.target.value)}
                disabled={stage === 'ocr'}
                className="ml-auto rounded-lg border border-navy-200 bg-white px-2 py-1 text-xs font-semibold text-navy-800 focus:border-teal-500 focus:outline-none"
              >
                {OCR_LANGUAGES.map((l) => (
                  <option key={l.value} value={l.value}>
                    {l.label}
                  </option>
                ))}
              </select>
            </label>

            {/* Document Preview Card */}
            <div className="relative overflow-hidden rounded-3xl border border-navy-100 bg-white p-5 shadow-elevated">
              {stage === 'ocr' && (
                <div className="pointer-events-none absolute inset-0 z-20 bg-navy-900/10 backdrop-blur-[1px]">
                  <div className="animate-scan-line absolute left-0 right-0 h-1 bg-gradient-to-r from-transparent via-teal-400 to-transparent shadow-[0_0_18px_rgba(20,184,166,0.9)] motion-reduce:hidden" />
                </div>
              )}

              <div className="mb-3 flex items-center justify-between">
                <div className="flex min-w-0 items-center gap-2 text-xs font-semibold text-navy-600">
                  <FileImage className="h-4 w-4 shrink-0 text-teal-600" />
                  <span className="truncate">{image ? image.name : 'No prescription selected'}</span>
                </div>
                {(image || stage !== 'idle') && (
                  <button
                    type="button"
                    onClick={handleReset}
                    className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-semibold text-navy-500 hover:bg-navy-50 hover:text-navy-800"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    <span>Reset</span>
                  </button>
                )}
              </div>

              {image ? (
                <div className="relative overflow-hidden rounded-2xl border border-navy-100 bg-navy-950">
                  <img
                    src={image.previewUrl}
                    alt={image.isSample ? 'Generated sample prescription' : 'Uploaded prescription preview'}
                    className="max-h-80 w-full bg-white object-contain"
                  />
                  <span className="absolute bottom-2.5 right-2.5 rounded-full bg-navy-900/85 px-2.5 py-1 text-[11px] font-semibold text-teal-300 backdrop-blur-sm">
                    {image.isSample ? 'Generated sample image' : `${image.sizeKb} KB · Local only`}
                  </span>
                </div>
              ) : (
                <div className="flex flex-col items-center justify-center rounded-2xl border border-navy-100 bg-navy-50/70 px-6 py-12 text-center">
                  <FileImage className="h-10 w-10 text-navy-300" />
                  <p className="mt-2 text-sm font-semibold text-navy-700">Your image will appear here</p>
                  <p className="mt-1 text-xs text-navy-500">
                    For best results use a flat, well-lit photo of a printed or clearly written
                    prescription.
                  </p>
                </div>
              )}
            </div>
          </div>

          {/* Right Panel */}
          <div
            className="flex flex-col justify-between rounded-3xl border border-navy-100 bg-navy-50/40 p-6 shadow-soft lg:col-span-7 sm:p-8"
            aria-live="polite"
          >
            {stage === 'idle' && (
              <div className="py-6">
                <h3 className="font-display text-xl font-bold text-navy-900">How the scanner works</h3>
                <ol className="mt-5 space-y-3">
                  {[
                    ['Upload a prescription image', 'Or use the generated sample prescription to try it out.'],
                    ['Review the extracted text', 'OCR can misread handwriting. Correct any mistakes before searching.'],
                    ['Look up medicines', 'Each line is compared with medicine names in the dataset. You confirm which one is correct.'],
                  ].map(([title, detail], idx) => (
                    <li key={title} className="flex gap-3 rounded-2xl border border-navy-100 bg-white px-4 py-3">
                      <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-navy-900 font-mono text-xs font-bold text-teal-300">
                        {idx + 1}
                      </span>
                      <div>
                        <p className="text-sm font-bold text-navy-900">{title}</p>
                        <p className="text-xs text-navy-500">{detail}</p>
                      </div>
                    </li>
                  ))}
                </ol>
              </div>
            )}

            {stage === 'ocr' && (
              <div className="flex h-full flex-col justify-center py-10">
                <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-navy-900 text-teal-400 shadow-elevated">
                  <Sparkles className="h-7 w-7 animate-pulse" />
                </div>
                <h3 className="mt-5 text-center font-display text-xl font-bold text-navy-900">
                  Reading prescription text…
                </h3>
                <p className="mt-1 text-center text-sm text-navy-500">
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
                            ? 'border-teal-200 bg-teal-50 text-teal-900'
                            : current
                              ? 'border-navy-300 bg-white text-navy-900 shadow-sm'
                              : 'border-navy-100 bg-white/50 text-navy-400'
                        }`}
                      >
                        <div className="flex items-center gap-3">
                          {current ? (
                            <Loader2 className="h-4 w-4 shrink-0 animate-spin text-navy-700" />
                          ) : (
                            <CheckCircle2 className={`h-4 w-4 shrink-0 ${completed ? 'text-teal-600' : 'text-navy-300'}`} />
                          )}
                          <span>{step.label}</span>
                          {step.key === 'recognize' && current && (
                            <span className="ml-auto font-mono">{Math.round(ocrProgress * 100)}%</span>
                          )}
                        </div>
                        {step.key === 'recognize' && current && (
                          <div
                            className="mt-2 h-1.5 overflow-hidden rounded-full bg-navy-100"
                            role="progressbar"
                            aria-valuemin={0}
                            aria-valuemax={100}
                            aria-valuenow={Math.round(ocrProgress * 100)}
                            aria-label="OCR progress"
                          >
                            <div
                              className="h-full rounded-full bg-teal-500 transition-all"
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
                  className="mx-auto mt-6 inline-flex items-center gap-1.5 rounded-xl border border-navy-200 bg-white px-4 py-2 text-xs font-semibold text-navy-700 hover:bg-navy-50"
                >
                  <X className="h-3.5 w-3.5" />
                  Cancel
                </button>
              </div>
            )}

            {(stage === 'review' || stage === 'matching') && (
              <div>
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-navy-100 pb-4">
                  <div>
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-navy-400">
                      Step 2 · Review text
                    </span>
                    <h3 className="mt-1 font-display text-xl font-bold text-navy-900">
                      {image ? 'Extracted text' : 'Enter prescription text'}
                    </h3>
                  </div>
                  {ocrConfidence !== null && (
                    <div className="text-right">
                      <span className="text-[11px] font-semibold uppercase tracking-wider text-navy-400">
                        OCR read confidence
                      </span>
                      <p className="text-sm font-bold text-navy-800">{ocrConfidence}%</p>
                    </div>
                  )}
                </div>

                {ocrConfidence !== null && (
                  <p className="mt-3 text-xs text-navy-500">
                    OCR read confidence is the OCR engine&apos;s estimate of how clearly it read the
                    characters. It does not tell you whether a medicine was identified correctly.
                  </p>
                )}

                {errorMessage && (
                  <div role="alert" className="mt-4 flex items-start gap-2.5 rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
                    <span>{errorMessage}</span>
                  </div>
                )}

                <label htmlFor="ocr-text" className="mt-4 flex items-center gap-1.5 text-xs font-semibold text-navy-600">
                  <PencilLine className="h-3.5 w-3.5 text-teal-600" />
                  Correct any OCR mistakes. One medicine per line works best.
                </label>
                <textarea
                  id="ocr-text"
                  value={ocrText}
                  onChange={(e) => setOcrText(e.target.value)}
                  rows={9}
                  placeholder={'e.g.\nTab. Dolo 650 - 1 tab TDS\nTab. Pan 40 - 1 OD'}
                  className="mt-2 w-full rounded-2xl border border-navy-200 bg-white p-4 font-mono text-xs leading-relaxed text-navy-900 placeholder:text-navy-300 focus:border-teal-500 focus:outline-none focus:ring-4 focus:ring-teal-500/10"
                />

                <div className="mt-4 flex flex-wrap items-center gap-3">
                  <button
                    type="button"
                    onClick={handleFindMedicines}
                    disabled={!ocrText.trim() || stage === 'matching'}
                    className="inline-flex items-center gap-2 rounded-xl bg-navy-900 px-5 py-2.5 text-sm font-semibold text-white transition-all hover:bg-teal-600 disabled:cursor-not-allowed disabled:opacity-50"
                  >
                    {stage === 'matching' ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Search className="h-4 w-4 text-teal-300" />
                    )}
                    {stage === 'matching' ? 'Looking up medicines…' : 'Find medicines in dataset'}
                  </button>
                  {image && (
                    <button
                      type="button"
                      onClick={() => runOcr(image.input)}
                      className="text-xs font-semibold text-navy-500 underline-offset-2 hover:text-navy-800 hover:underline"
                    >
                      Run OCR again
                    </button>
                  )}
                </div>
              </div>
            )}

            {stage === 'results' && (
              <div>
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-navy-100 pb-4">
                  <div>
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-navy-400">
                      Step 3 · Possible medicines
                    </span>
                    <h3 className="mt-1 font-display text-xl font-bold text-navy-900">
                      {foundCount} of {results.length} line{results.length === 1 ? '' : 's'} matched names in the dataset
                    </h3>
                  </div>
                  <button
                    type="button"
                    onClick={() => setStage('review')}
                    className="inline-flex items-center gap-1.5 rounded-xl border border-navy-200 bg-white px-3 py-1.5 text-xs font-semibold text-navy-700 hover:bg-navy-50"
                  >
                    <PencilLine className="h-3.5 w-3.5" />
                    Edit text
                  </button>
                </div>

                <p className="mt-3 text-xs text-navy-500">
                  <strong className="text-navy-700">Text similarity</strong> shows how closely the
                  scanned text resembles a name in the dataset. It is not a medicine match score.
                  Please confirm each medicine against the original prescription.
                </p>

                {results.length === 0 ? (
                  <div className="mt-5 rounded-2xl border border-dashed border-navy-200 bg-white p-6 text-center text-sm text-navy-500">
                    No medicine names were recognised. Check the text for OCR mistakes, or try a
                    clearer image.
                  </div>
                ) : (
                  <div className="mt-5 space-y-4">
                    {results.map((line, idx) => (
                      <div key={`${line.text}-${idx}`} className="rounded-2xl border border-navy-100 bg-white p-5 shadow-soft">
                        <p className="font-mono text-xs text-navy-500">
                          <span className="font-sans font-semibold text-navy-400">Prescription line: </span>
                          {line.text}
                        </p>

                        {line.matches.length === 0 ? (
                          <p className="mt-3 flex items-center gap-2 text-xs font-semibold text-amber-800">
                            <AlertTriangle className="h-4 w-4 text-amber-600" />
                            Not found in the current dataset. Check the spelling in Step 2.
                          </p>
                        ) : (
                          <ul className="mt-3 space-y-2.5">
                            {line.matches.map((match) => {
                              const m = match.medicine;
                              return (
                                <li
                                  key={m.id}
                                  className="flex flex-col justify-between gap-3 rounded-xl border border-navy-100 px-4 py-3 transition-colors hover:border-teal-300 sm:flex-row sm:items-center"
                                >
                                  <div>
                                    <div className="flex flex-wrap items-center gap-2">
                                      <span className="font-display text-base font-bold text-navy-900">{m.brand_name}</span>
                                      <span className="rounded-full bg-navy-100 px-2 py-0.5 text-[11px] font-semibold text-navy-700">
                                        Text similarity {match.text_similarity}%
                                      </span>
                                      {m.is_sample && (
                                        <span className="rounded-full border border-amber-200 bg-amber-50 px-2 py-0.5 text-[11px] font-semibold text-amber-800">
                                          Demo data
                                        </span>
                                      )}
                                    </div>
                                    <p className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-navy-700">
                                      <FlaskConical className="h-3.5 w-3.5 text-teal-600" />
                                      {m.composition} · {m.dosage_form}
                                    </p>
                                    <p className="text-[11px] text-navy-400">
                                      Compared “{match.matched_text}” with the {match.compared_with}
                                    </p>
                                  </div>
                                  <button
                                    type="button"
                                    onClick={() => onCompareMedicine(m.id)}
                                    className="inline-flex shrink-0 items-center gap-1.5 self-start rounded-xl bg-navy-900 px-4 py-2.5 text-xs font-semibold text-white transition-all hover:bg-teal-600 sm:self-center"
                                  >
                                    <span>View alternatives</span>
                                    <ArrowRight className="h-3.5 w-3.5" />
                                  </button>
                                </li>
                              );
                            })}
                          </ul>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {stage === 'error' && (
              <div className="flex h-full flex-col items-center justify-center py-10 text-center" role="alert">
                <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-red-50 text-red-600">
                  <AlertTriangle className="h-6 w-6" />
                </div>
                <h3 className="mt-4 font-display text-lg font-bold text-navy-900">Something went wrong</h3>
                <p className="mt-1 max-w-md text-sm text-navy-600">{errorMessage}</p>
                <div className="mt-5 flex gap-2">
                  {image && (
                    <button
                      type="button"
                      onClick={() => runOcr(image.input)}
                      className="rounded-xl bg-navy-900 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-600"
                    >
                      Try again
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={handleReset}
                    className="rounded-xl border border-navy-200 bg-white px-4 py-2 text-xs font-semibold text-navy-700 hover:bg-navy-50"
                  >
                    Start over
                  </button>
                </div>
              </div>
            )}

            {/* Safety Reminder Footer */}
            <div className="mt-6 flex items-start gap-2.5 rounded-2xl border border-navy-100 bg-white px-4 py-3 text-xs text-navy-500">
              <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-teal-600" />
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
