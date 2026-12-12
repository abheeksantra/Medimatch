// Which dataset this build describes. The public Vercel deployment is built with
// `npm run build:demo` (Vite mode "demo", see .env.demo), because the C-DAC CDCI
// catalogue's redistribution licence is unconfirmed. Local builds keep the
// C-DAC wording.
export const IS_DEMO_DATASET = import.meta.env.VITE_MEDIMATCH_DATASET === 'demo';

export const DATASET_COPY = IS_DEMO_DATASET
  ? {
      badge: 'Demo catalogue',
      matchLabel: 'Same demo generic formulation record',
      groupingVerb: 'have',
      groupingRule: 'the same listed composition and dosage form in the demo list',
      groupingRuleShort: 'share the same listed composition and dosage form',
      searchIntro:
        'Search a small demo list of 36 common brands, then open a comparison group to see the brands listed with the same composition and dosage form.',
      howItWorksDetails:
        "See each brand's generic formulation, dose form and manufacturer from the demo list.",
      howItWorksGroup:
        'Review up to four brands listed with the same composition and dosage form side by side, with manufacturer details.',
      trustGrouping:
        'Brands are grouped only when they have the same listed composition and dosage form. That is a data-linkage rule, not proof of clinical interchangeability.',
      trustLabelled: 'Every record shows its demo identifiers and source. Categories are heuristic demo labels.',
      footerData:
        'College project demo. Uses a small hand-compiled list of 36 common brands (not an official catalogue), with no prices.',
      footerDisclaimerGroup: 'Brands listed with the same composition',
      searchExamples: 'e.g., Dolo, Metformin, Cipla',
      quickSearches: ['Dolo', 'Metformin', 'Atorvastatin', 'Pantoprazole', 'Amlodipine'],
    }
  : {
      badge: 'C-DAC catalogue',
      matchLabel: 'Same C-DAC generic formulation record',
      groupingVerb: 'share',
      groupingRule: 'the same C-DAC Generic Identifier',
      groupingRuleShort: 'share its C-DAC Generic Identifier',
      searchIntro:
        'Search 1,200 brand records from the C-DAC catalogue, then open a comparison group to see the four brands linked to the same C-DAC generic formulation record.',
      howItWorksDetails:
        "See each brand's generic formulation, dose form, manufacturer and source details from the C-DAC catalogue.",
      howItWorksGroup:
        'Review the four brands linked to the same C-DAC generic formulation record side by side, with manufacturer and source details.',
      trustGrouping:
        'Brands are grouped only when they share one C-DAC Generic Identifier. That is a data-linkage rule, not proof of clinical interchangeability.',
      trustLabelled: 'Every record shows its C-DAC identifiers and source. Categories are heuristic demo labels.',
      footerData: 'College project demo. Uses a 1,200-brand sample of the C-DAC CDCI catalogue, which contains no prices.',
      footerDisclaimerGroup: 'Brands that share a C-DAC generic formulation record',
      searchExamples: 'e.g., Omniclav, Metformin, Cipla',
      quickSearches: ['Omniclav', 'Metformin', 'Atorvastatin', 'Pantoprazole', 'Cetirizine'],
    };
