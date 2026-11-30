import React, { useState, useCallback } from 'react';
import Navbar from './components/Navbar';
import HeroSection from './components/HeroSection';
import MedicineSearchSection from './components/MedicineSearchSection';
import PrescriptionUploadSection from './components/PrescriptionUploadSection';
import HowItWorksSection from './components/HowItWorksSection';
import Footer from './components/Footer';

export default function App() {
  // A "search request" sent to the search section from elsewhere on the page.
  // nonce changes on every request so repeating the same search still triggers it.
  const [externalSearch, setExternalSearch] = useState({ query: '', medicineId: null, nonce: 0 });

  const scrollToSection = useCallback((selector) => {
    const el = document.querySelector(selector);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, []);

  const handleHeroSearch = useCallback(
    (query) => {
      setExternalSearch((prev) => ({ query, medicineId: null, nonce: prev.nonce + 1 }));
      scrollToSection('#search-medicines');
    },
    [scrollToSection]
  );

  const handleCompareFromPrescription = useCallback(
    (medicineId) => {
      setExternalSearch((prev) => ({ query: '', medicineId, nonce: prev.nonce + 1 }));
      scrollToSection('#search-medicines');
    },
    [scrollToSection]
  );

  return (
    <div className="flex min-h-screen flex-col bg-white text-navy-900">
      <Navbar onNavigate={scrollToSection} />

      <main className="flex-1">
        <HeroSection
          onHeroSearch={handleHeroSearch}
          onGoToUpload={() => scrollToSection('#upload-rx')}
        />

        <MedicineSearchSection externalSearch={externalSearch} />

        <PrescriptionUploadSection onCompareMedicine={handleCompareFromPrescription} />

        <HowItWorksSection />
      </main>

      <Footer />
    </div>
  );
}
