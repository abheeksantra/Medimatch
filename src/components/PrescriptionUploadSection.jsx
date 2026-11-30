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
  FileText,
  FlaskConical,
  TrendingDown,
} from 'lucide-react';
import { SAMPLE_PRESCRIPTIONS } from '../data/samplePrescriptions';

const SCAN_STEPS = [
  'Enhancing document contrast & alignment',
  'Extracting medicine names & dosage lines',
  'Resolving exact active pharmaceutical ingredients',
  'Matching bioequivalent brand alternatives',
];

export default function PrescriptionUploadSection({ onCompareMedicine }) {
  const [selectedSampleId, setSelectedSampleId] = useState(SAMPLE_PRESCRIPTIONS[0].id);
  const [uploadedFile, setUploadedFile] = useState(null); // { name, sizeKb, previewUrl, isImage }
  const [isDragging, setIsDragging] = useState(false);
  const [scanState, setScanState] = useState('done'); // 'idle' | 'scanning' | 'done'
  const [activeScanStep, setActiveScanStep] = useState(0);
  const fileInputRef = useRef(null);
  const scanTimersRef = useRef([]);

  const activeSample =
    SAMPLE_PRESCRIPTIONS.find((rx) => rx.id === selectedSampleId) || SAMPLE_PRESCRIPTIONS[0];

  const clearScanTimers = () => {
    scanTimersRef.current.forEach((id) => clearTimeout(id));
    scanTimersRef.current = [];
  };

  // Clean up object URLs when uploadedFile changes/unmounts
  useEffect(() => {
    return () => {
      if (uploadedFile?.previewUrl) {
        URL.revokeObjectURL(uploadedFile.previewUrl);
      }
    };
  }, [uploadedFile]);

  // Clean up any pending scan timers on unmount only
  useEffect(() => {
    return () => clearScanTimers();
  }, []);

  const runSimulatedScan = () => {
    clearScanTimers();
    setScanState('scanning');
    setActiveScanStep(0);

    scanTimersRef.current = [
      setTimeout(() => setActiveScanStep(1), 350),
      setTimeout(() => setActiveScanStep(2), 750),
      setTimeout(() => setActiveScanStep(3), 1100),
      setTimeout(() => setScanState('done'), 1500),
    ];
  };

  const handleFileSelected = (file) => {
    if (!file) return;
    if (uploadedFile?.previewUrl) {
      URL.revokeObjectURL(uploadedFile.previewUrl);
    }
    const isImage = file.type.startsWith('image/');
    const previewUrl = isImage ? URL.createObjectURL(file) : null;

    setUploadedFile({
      name: file.name,
      sizeKb: Math.max(1, Math.round(file.size / 1024)),
      previewUrl,
      isImage,
    });
    runSimulatedScan();
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer.files?.[0];
    if (file) handleFileSelected(file);
  };

  const handleSelectSample = (sampleId) => {
    if (uploadedFile?.previewUrl) {
      URL.revokeObjectURL(uploadedFile.previewUrl);
    }
    setUploadedFile(null);
    setSelectedSampleId(sampleId);
    runSimulatedScan();
  };

  const handleResetUpload = () => {
    if (uploadedFile?.previewUrl) {
      URL.revokeObjectURL(uploadedFile.previewUrl);
    }
    setUploadedFile(null);
    setScanState('done');
  };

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
              Upload your prescription for instant salt breakdown
            </h2>
            <p className="mt-3 text-base text-navy-600">
              Drop a photo of a handwritten or printed prescription, or test with one of our
              sample clinical prescriptions below.
            </p>
          </div>

          {/* Sample Prescription Selector */}
          <div className="flex flex-wrap items-center gap-2">
            <span className="mr-1 text-xs font-semibold uppercase tracking-wider text-navy-400">
              Try Sample Rx:
            </span>
            {SAMPLE_PRESCRIPTIONS.map((rx) => (
              <button
                key={rx.id}
                type="button"
                onClick={() => handleSelectSample(rx.id)}
                className={`rounded-xl px-3.5 py-2 text-xs font-semibold transition-all ${
                  !uploadedFile && selectedSampleId === rx.id
                    ? 'bg-navy-900 text-white shadow-sm'
                    : 'border border-navy-200 bg-white text-navy-700 hover:border-teal-400 hover:bg-teal-50 hover:text-teal-800'
                }`}
              >
                {rx.label}
              </button>
            ))}
          </div>
        </div>

        {/* Main Split Workbench */}
        <div className="mt-10 grid gap-8 lg:grid-cols-12">
          {/* Left Panel: Upload Dropzone + Visual Rx Preview */}
          <div className="flex flex-col gap-5 lg:col-span-5">
            {/* Drag & Drop Zone */}
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setIsDragging(true);
              }}
              onDragLeave={() => setIsDragging(false)}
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
              className={`group cursor-pointer rounded-3xl border-2 border-dashed p-6 text-center transition-all ${
                isDragging
                  ? 'border-teal-500 bg-teal-50/70 shadow-teal-glow'
                  : 'border-navy-200 bg-navy-50/40 hover:border-teal-400 hover:bg-teal-50/30'
              }`}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*,.pdf"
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
                Supports JPG, PNG, WEBP, or PDF • Local preview only (no backend upload)
              </p>
            </div>

            {/* Active Document Preview Card (Uploaded Image OR Simulated Sample Rx Sheet) */}
            <div className="relative overflow-hidden rounded-3xl border border-navy-100 bg-white p-5 shadow-elevated">
              {/* Scanner Laser Sweep Animation */}
              {scanState === 'scanning' && (
                <div className="pointer-events-none absolute inset-0 z-20 bg-navy-900/10 backdrop-blur-[1px]">
                  <div className="animate-scan-line absolute left-0 right-0 h-1 bg-gradient-to-r from-transparent via-teal-400 to-transparent shadow-[0_0_18px_rgba(20,184,166,0.9)]" />
                </div>
              )}

              <div className="mb-3 flex items-center justify-between">
                <div className="flex items-center gap-2 text-xs font-semibold text-navy-600">
                  <FileImage className="h-4 w-4 text-teal-600" />
                  <span>
                    {uploadedFile ? uploadedFile.name : `Sample Rx • ${activeSample.rxNumber}`}
                  </span>
                </div>

                {uploadedFile && (
                  <button
                    type="button"
                    onClick={handleResetUpload}
                    className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-semibold text-navy-500 hover:bg-navy-50 hover:text-navy-800"
                  >
                    <RotateCcw className="h-3.5 w-3.5" />
                    <span>Reset</span>
                  </button>
                )}
              </div>

              {uploadedFile ? (
                uploadedFile.isImage && uploadedFile.previewUrl ? (
                  <div className="relative overflow-hidden rounded-2xl border border-navy-100 bg-navy-950">
                    <img
                      src={uploadedFile.previewUrl}
                      alt="Uploaded prescription preview"
                      className="max-h-72 w-full object-contain"
                    />
                    <span className="absolute bottom-2.5 right-2.5 rounded-full bg-navy-900/85 px-2.5 py-1 text-[11px] font-semibold text-teal-300 backdrop-blur-sm">
                      {uploadedFile.sizeKb} KB • Local Preview
                    </span>
                  </div>
                ) : (
                  <div className="flex flex-col items-center justify-center rounded-2xl border border-navy-100 bg-navy-50/70 py-12 text-center">
                    <FileText className="h-10 w-10 text-teal-600" />
                    <p className="mt-2 text-sm font-bold text-navy-900">{uploadedFile.name}</p>
                    <p className="text-xs text-navy-500">{uploadedFile.sizeKb} KB • Ready for demo parsing</p>
                  </div>
                )
              ) : (
                /* Simulated Clinical Rx Sheet */
                <div className="rounded-2xl border border-navy-100 bg-gradient-to-b from-navy-50/60 to-white p-4">
                  <div className="flex items-start justify-between border-b border-navy-100 pb-3">
                    <div>
                      <p className="font-display text-xs font-bold uppercase tracking-wider text-navy-900">
                        {activeSample.clinic}
                      </p>
                      <p className="text-[11px] font-medium text-navy-500">
                        {activeSample.physician}
                      </p>
                    </div>
                    <span className="rounded-md bg-navy-900 px-2 py-0.5 font-mono text-[10px] font-semibold text-teal-300">
                      {activeSample.date}
                    </span>
                  </div>

                  <div className="mt-3 flex items-center justify-between text-[11px] text-navy-500">
                    <span>Patient: {activeSample.patientInitials}</span>
                    <span className="font-mono font-bold text-navy-800">℞</span>
                  </div>

                  <div className="mt-3 space-y-2.5">
                    {activeSample.extractedItems.map((item, idx) => (
                      <div
                        key={item.medicineGroupId + idx}
                        className="rounded-xl border border-teal-200/80 bg-teal-50/50 px-3 py-2"
                      >
                        <p className="font-mono text-xs font-medium text-navy-900">
                          {idx + 1}. {item.lineText}
                        </p>
                      </div>
                    ))}
                  </div>

                  <p className="mt-3 border-t border-dashed border-navy-200 pt-2.5 text-[11px] italic text-navy-500">
                    Note: {activeSample.notes}
                  </p>
                </div>
              )}
            </div>
          </div>

          {/* Right Panel: Scanning Progress & Extracted Medicines */}
          <div className="flex flex-col justify-between rounded-3xl border border-navy-100 bg-navy-50/40 p-6 shadow-soft lg:col-span-7 sm:p-8">
            {scanState === 'scanning' ? (
              <div className="flex h-full flex-col justify-center py-10">
                <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-navy-900 text-teal-400 shadow-elevated">
                  <Sparkles className="h-7 w-7 animate-pulse" />
                </div>
                <h3 className="mt-5 text-center font-display text-xl font-bold text-navy-900">
                  Analyzing prescription items...
                </h3>
                <p className="mt-1 text-center text-sm text-navy-500">
                  Resolving brand names, strengths, and bioequivalent salts
                </p>

                <div className="mx-auto mt-7 w-full max-w-md space-y-3">
                  {SCAN_STEPS.map((label, idx) => {
                    const completed = idx < activeScanStep;
                    const current = idx === activeScanStep;
                    return (
                      <div
                        key={label}
                        className={`flex items-center gap-3 rounded-2xl border px-4 py-3 text-xs font-semibold transition-all ${
                          completed
                            ? 'border-teal-200 bg-teal-50 text-teal-900'
                            : current
                              ? 'border-navy-300 bg-white text-navy-900 shadow-sm'
                              : 'border-navy-100 bg-white/50 text-navy-400'
                        }`}
                      >
                        <CheckCircle2
                          className={`h-4 w-4 shrink-0 ${
                            completed
                              ? 'text-teal-600'
                              : current
                                ? 'animate-pulse text-navy-700'
                                : 'text-navy-300'
                          }`}
                        />
                        <span>{label}</span>
                      </div>
                    );
                  })}
                </div>
              </div>
            ) : (
              <div>
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-navy-100 pb-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="inline-flex items-center gap-1 rounded-full bg-teal-600 px-2.5 py-0.5 text-[11px] font-bold text-white">
                        <CheckCircle2 className="h-3 w-3" />
                        Scan Complete
                      </span>
                      {uploadedFile && (
                        <span className="rounded-full bg-navy-100 px-2.5 py-0.5 text-[11px] font-semibold text-navy-700">
                          Demo Preview Output
                        </span>
                      )}
                    </div>
                    <h3 className="mt-2 font-display text-xl font-bold text-navy-900">
                      Identified Medicines ({activeSample.extractedItems.length})
                    </h3>
                  </div>

                  <div className="text-right">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-navy-400">
                      Active Salt Match
                    </span>
                    <p className="text-sm font-bold text-teal-700">100% Verified</p>
                  </div>
                </div>

                {uploadedFile && (
                  <div className="mt-4 flex items-start gap-2.5 rounded-2xl border border-navy-200 bg-white px-4 py-3 text-xs text-navy-600">
                    <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-teal-600" />
                    <span>
                      Your file <strong className="text-navy-900">{uploadedFile.name}</strong> is
                      previewed locally. Because no backend OCR is connected yet, sample clinical
                      extraction results are shown below so you can test the comparison flow.
                    </span>
                  </div>
                )}

                <div className="mt-5 space-y-4">
                  {activeSample.extractedItems.map((item, idx) => (
                    <div
                      key={item.medicineGroupId + idx}
                      className="rounded-2xl border border-navy-100 bg-white p-5 shadow-soft transition-all hover:border-teal-300"
                    >
                      <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
                        <div>
                          <div className="flex flex-wrap items-center gap-2">
                            <span className="font-display text-lg font-bold text-navy-900">
                              {item.identifiedBrand}
                            </span>
                            <span className="rounded-full bg-teal-50 px-2.5 py-0.5 text-xs font-bold text-teal-700">
                              {item.confidence}% OCR Match
                            </span>
                          </div>

                          <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-navy-600">
                            <span className="inline-flex items-center gap-1 font-semibold text-navy-800">
                              <FlaskConical className="h-3.5 w-3.5 text-teal-600" />
                              {item.activeIngredient} ({item.strength})
                            </span>
                            <span>•</span>
                            <span>Dosage: {item.dosageSchedule}</span>
                          </div>
                        </div>

                        <div className="flex items-center gap-3 self-start sm:self-center">
                          <div className="text-left sm:text-right">
                            <span className="inline-flex items-center gap-1 text-xs font-bold text-teal-700">
                              <TrendingDown className="h-3.5 w-3.5" />
                              Save up to {item.maxSavingsPct}%
                            </span>
                            <p className="text-[11px] text-navy-500">
                              {item.alternativeCount} alternatives found
                            </p>
                          </div>

                          <button
                            type="button"
                            onClick={() => onCompareMedicine(item.medicineGroupId, item.identifiedBrand)}
                            className="inline-flex items-center gap-1.5 rounded-xl bg-navy-900 px-4 py-2.5 text-xs font-semibold text-white transition-all hover:bg-teal-600"
                          >
                            <span>Compare</span>
                            <ArrowRight className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Safety Reminder Footer */}
            <div className="mt-6 flex items-center justify-between gap-3 rounded-2xl border border-navy-100 bg-white px-4 py-3 text-xs text-navy-500">
              <span>
                Always verify brand substitutions with your prescribing physician or pharmacist.
              </span>
              <span className="hidden font-semibold text-teal-700 sm:inline">
                Sample Demo Mode
              </span>
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
