import React, { useState, useCallback } from 'react';
import Navbar from './components/Navbar';
import HeroSection from './components/HeroSection';
import MedicineSearchSection from './components/MedicineSearchSection';
import PrescriptionUploadSection from './components/PrescriptionUploadSection';
import HowItWorksSection from './components/HowItWorksSection';
import Footer from './components/Footer';
import { MEDICINE_GROUPS } from './data/sampleMedicines';

export default function App() {
  const [activeGroupId, setActiveGroupId] = useState(MEDICINE_GROUPS[0].id);
  const [externalSearch, setExternalSearch] = useState({ query: '', nonce: 0 });

  const scrollToSection = useCallback((selector) => {
    const el = document.querySelector(selector);
    if (el) {
      el.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }
  }, []);

  const handleHeroSearch = useCallback(
    (query) => {
      setExternalSearch((prev) => ({ query, nonce: prev.nonce + 1 }));
      scrollToSection('#search-medicines');
    },
    [scrollToSection]
  );

  const handleCompareFromPrescription = useCallback(
    (groupId, brandLabel) => {
      setActiveGroupId(groupId);
      setExternalSearch((prev) => ({ query: brandLabel, nonce: prev.nonce + 1 }));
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

        <MedicineSearchSection
          activeGroupId={activeGroupId}
          onSelectGroup={setActiveGroupId}
          externalSearch={externalSearch}
        />

        <PrescriptionUploadSection onCompareMedicine={handleCompareFromPrescription} />

        <HowItWorksSection />
      </main>

      <Footer />
    </div>
  );
}
