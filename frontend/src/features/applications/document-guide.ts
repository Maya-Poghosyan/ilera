// What each document programs ask for is, where to get it.
// Links point to official pages only.

export interface DocumentGuide {
  id: string;
  title: string;
  note?: string;
  whatLabel?: string;
  what: string[];
  where: string[];
  example?: { label: string; url: string };
  /** Words in a program's own document names that mean this document. */
  keywords: string[];
}

const ACCEPTED_PHOTO_IDS = [
  "State-issued driver's license or DMV ID card",
  "U.S. passport or passport card",
  "U.S. military ID card",
  "Native American or Alaskan Native tribal photo ID",
  "Permanent Resident Card (Green Card) or Employment Authorization Card",
];

export const DOCUMENT_GUIDES: Record<string, DocumentGuide> = {
  recipient_photo_id: {
    id: "recipient_photo_id",
    title: "Care Recipient Photo ID",
    whatLabel: "Accepted photo IDs",
    what: ACCEPTED_PHOTO_IDS,
    where: [],
    keywords: ["recipient photo id", "care recipient photo id", "recipient id", "care recipient id", "recipient identification", "photo id of recipient"],
  },
  caregiver_photo_id: {
    id: "caregiver_photo_id",
    title: "Caregiver Photo ID",
    whatLabel: "Accepted photo IDs",
    what: ACCEPTED_PHOTO_IDS,
    where: [],
    keywords: ["caregiver photo id", "provider photo id", "caregiver id", "provider id", "your photo id", "photo id of caregiver"],
  },
  photo_id: {
    id: "photo_id",
    title: "Photo ID",
    whatLabel: "Accepted photo IDs",
    what: ACCEPTED_PHOTO_IDS,
    where: [],
    keywords: ["photo id", "identification", "driver", "license", "passport", "proof of identity", "id card"],
  },
  social_security_card: {
    id: "social_security_card",
    title: "Social Security card",
    what: [
      "A small blue-and-white card with 'SOCIAL SECURITY' printed across the top",
      "Shows the 9-digit Social Security number (XXX-XX-XXXX), printed legal name, and a signature line",
    ],
    where: ["Kept with important papers at home", "A replacement comes from Social Security, online or at an office"],
    example: { label: "my Social Security account", url: "https://www.ssa.gov/myaccount/" },
    keywords: ["social security card", "social security number", "ssn"],
  },
  medi_cal_card: {
    id: "medi_cal_card",
    title: "Medi-Cal card (Benefits Identification Card)",
    what: [
      "A white-and-blue plastic Benefits Identification Card (BIC) with 'Medi-Cal' or 'California' on top",
      "Shows the member's full name, date of birth, 14-character Medi-Cal ID (BIC) number, and issue date",
    ],
    where: ["Kept with the person's wallet or medical papers", "A replacement comes from the county social services office"],
    keywords: ["medi-cal", "medi-cal card", "benefits identification", "bic", "medi-cal id", "proof of medi-cal"],
  },
  medicare_card: {
    id: "medicare_card",
    title: "Medicare card",
    what: [
      "A red, white, and blue card with 'Medicare' across the top banner",
      "Shows the member's name, 11-character Medicare Number, and Part A / Part B coverage start dates",
    ],
    where: ["Kept with the person's wallet or medical papers", "A replacement can be printed from a Medicare.gov account"],
    example: { label: "Your Medicare card (Medicare.gov)", url: "https://www.medicare.gov/basics/get-started-with-medicare/using-medicare/your-medicare-card" },
    keywords: ["medicare card", "medicare number"],
  },
  benefit_letter: {
    id: "benefit_letter",
    title: "Social Security benefit letter",
    what: [
      "An official Social Security Administration letter titled 'Benefit Verification Letter' or 'Notice of Award'",
      "Shows the recipient's name, date of birth, benefit type (SSI, SSDI, or retirement), and monthly payment amount",
    ],
    where: ["Mailed by Social Security each year", "Download any time from a my Social Security account"],
    example: { label: "my Social Security account", url: "https://www.ssa.gov/myaccount/" },
    keywords: ["benefit letter", "award letter", "benefit verification", "ssi", "ssdi", "social security income", "proof of benefits"],
  },
  pay_stubs: {
    id: "pay_stubs",
    title: "Recent pay stubs",
    what: [
      "Recent payroll earnings statements (usually 1–2 pages per pay period)",
      "Shows employer and employee names, pay period dates, gross/net pay, and deductions like CA SDI",
    ],
    where: ["Given by the employer with each paycheck", "Often downloadable from the employer's payroll site"],
    keywords: ["pay stub", "paystub", "earnings", "wage", "proof of income", "income verification", "employment"],
  },
  tax_return: {
    id: "tax_return",
    title: "Tax return or W-2",
    what: [
      "IRS Form 1040 ('U.S. Individual Income Tax Return') or Form W-2 ('Wage and Tax Statement')",
      "Shows taxpayer name(s), filing status, tax year, and Adjusted Gross Income (1040) or Box 1–14 wages/deductions (W-2)",
    ],
    where: ["Kept with tax papers, or from whoever prepared the taxes", "Past returns can be downloaded from an IRS online account"],
    example: { label: "About Form 1040 (IRS)", url: "https://www.irs.gov/forms-pubs/about-form-1040" },
    keywords: ["tax return", "1040", "w-2", "w2", "tax"],
  },
  bank_statements: {
    id: "bank_statements",
    title: "Bank statements",
    what: [
      "Monthly checking or savings account summaries with the bank's header and logo",
      "Shows the account holder's name, statement dates, account number, and ending balance",
    ],
    where: ["Mailed by the bank, or downloaded from online banking"],
    keywords: ["bank", "asset", "savings", "account statement", "resources"],
  },
  health_insurance_card: {
    id: "health_insurance_card",
    title: "Other health insurance card",
    what: [
      "A wallet-sized card with the insurer's logo (private, employer, or Medicare Advantage)",
      "Shows the member name, member ID, group number, plan name, and insurer contact numbers on the back",
    ],
    where: ["Kept with the person's wallet or medical papers"],
    keywords: ["insurance card", "other health insurance", "private insurance", "health plan"],
  },
  proof_of_address: {
    id: "proof_of_address",
    title: "Proof of address",
    what: [
      "A recent utility bill, lease agreement, or official statement",
      "Shows the person's full name, residential street address, and a recent statement or lease date",
    ],
    where: ["Mailed bills, or downloaded from the utility's website"],
    keywords: ["proof of address", "residency", "utility bill", "lease", "rental agreement", "proof of residence"],
  },
  citizenship: {
    id: "citizenship",
    title: "Proof of citizenship or immigration status",
    whatLabel: "Accepted documents",
    what: [
      "U.S. passport or passport card",
      "U.S. birth certificate or Certificate of Naturalization / Citizenship (Form N-550 or N-560)",
      "Permanent Resident Card (Green Card, Form I-551)",
      "Employment Authorization Document (Form I-766)",
      "Form I-94 (Arrival/Departure Record) with refugee, asylum, parole, or COFA admission stamp",
      "Valid foreign passport with U.S. visa or USCIS notice (Form I-797) showing current or pending status",
    ],
    where: [],
    keywords: ["citizenship", "immigration", "birth certificate", "green card", "residency status"],
  },
  ihss_health_certification: {
    id: "ihss_health_certification",
    title: "IHSS Health Care Certification (form SOC 873)",
    what: [
      "A 2-page state form headed 'IHSS Program Health Care Certification (SOC 873)'",
      "Includes applicant info, checkboxes for daily living care needs, and the clinician's signature, license number, and date",
    ],
    where: [
      "The county IHSS office mails it after you apply, or print it from the link",
      "Take it to the person's doctor to complete and sign",
      "Return it to the county, usually within 45 days",
    ],
    example: { label: "SOC 873 form (CDSS)", url: "https://www.cdss.ca.gov/cdssweb/entres/forms/English/SOC873.pdf" },
    keywords: ["soc 873", "health care certification", "clinician", "medical statement", "adl", "physician", "doctor's statement", "provider statement", "medical certification of need"],
  },
  pfl_medical_certification: {
    id: "pfl_medical_certification",
    title: "Doctor's certification for family leave",
    what: [
      "EDD form DE 2501F ('Claim for Paid Family Leave Benefits') — Part B ('Physician/Practitioner's Certification')",
      "Includes patient info, dates care is needed, and the treating clinician's signature and license details",
    ],
    where: ["Give the form to the care recipient's doctor to complete", "Your employer or EDD can also send it"],
    example: { label: "Form DE 2501F (EDD)", url: "https://www.edd.ca.gov/pdf_pub_ctr/de2501f.pdf" },
    keywords: ["de 2501", "medical certification", "certification of health care provider", "serious health condition"],
  },
  dd214: {
    id: "dd214",
    title: "Military discharge papers (DD-214)",
    what: [
      "A boxed defense form titled 'Certificate of Release or Discharge from Active Duty (DD Form 214)'",
      "Shows service member name, service dates (Blocks 12a–12b), and character of discharge (Block 24)",
    ],
    where: ["Kept with the veteran's important papers", "Copies can be requested from the National Archives"],
    example: { label: "Request military records (National Archives)", url: "https://www.archives.gov/veterans/military-service-records" },
    keywords: ["dd-214", "dd214", "discharge", "military service", "service record"],
  },
  va_rating_letter: {
    id: "va_rating_letter",
    title: "VA disability rating letter",
    what: [
      "An official Department of Veterans Affairs letter titled 'Benefit Summary and Service Verification'",
      "Shows the veteran's name, service dates, service-connected disability percentage, and monthly compensation",
    ],
    where: ["Mailed by the VA, or downloaded from VA.gov"],
    example: { label: "Download VA benefit letters (VA.gov)", url: "https://www.va.gov/records/download-va-letters/" },
    keywords: ["va rating", "disability rating", "va letter", "service-connected", "va benefit"],
  },
};

/** Documents worth uploading on each program's application: the ones holding its answers. */
const AUTOFILL_DOCUMENTS: Record<string, string[]> = {
  IHSS: ["recipient_photo_id", "caregiver_photo_id", "medi_cal_card", "social_security_card", "medicare_card", "benefit_letter"],
  "Medi-Cal": ["recipient_photo_id", "social_security_card", "pay_stubs", "benefit_letter", "tax_return", "medicare_card", "health_insurance_card", "bank_statements"],
  "VA Caregiver Support": ["recipient_photo_id", "caregiver_photo_id", "dd214", "va_rating_letter"],
  CHAMPVA: ["recipient_photo_id", "caregiver_photo_id", "dd214", "va_rating_letter", "medicare_card", "health_insurance_card"],
  "Paid Family Leave": ["caregiver_photo_id", "pay_stubs", "pfl_medical_certification"],
  "IHSS Provider": ["caregiver_photo_id", "social_security_card"],
};

export function autofillDocuments(program: string): DocumentGuide[] {
  return (AUTOFILL_DOCUMENTS[program] ?? []).map((id) => DOCUMENT_GUIDES[id]);
}

/** Optional autofill guides for a program, excluding any document already covered in `requiredDocuments`. */
export function optionalAutofillDocuments(program: string, requiredDocuments: string[]): DocumentGuide[] {
  const mandatoryLower = new Set(requiredDocuments.map((item) => item.toLowerCase()));
  const mandatoryGuideIds = new Set<string>();
  for (const item of requiredDocuments) {
    const primary = guideFor(item, program)?.id;
    if (primary) mandatoryGuideIds.add(primary);
    for (const part of item.split(/,\s*|\s*;\s*|\s+and\s+|\s+&\s+/i)) {
      const partId = guideFor(part, program)?.id;
      if (partId) mandatoryGuideIds.add(partId);
    }
  }
  return autofillDocuments(program).filter(
    (guide) => !mandatoryLower.has(guide.title.toLowerCase()) && !mandatoryGuideIds.has(guide.id),
  );
}

export const SUBMISSION_DOCUMENT_GUIDANCE: Record<string, { title: string; instructions: string; source: string }> = {
  "IHSS Provider": {
    title: "Required in person",
    instructions: "Bring your original, unexpired government photo ID and original Social Security card to the county when you return SOC 426. The county makes the copies.",
    source: "https://www.cdss.ca.gov/Forms/English/SOC426.pdf#page=3",
  },
  "Medi-Cal": {
    title: "Required if the agency asks for identity proof",
    instructions: "If Covered California asks you to confirm your identity, send a copy of an accepted document using the instructions in your notice or account.",
    source: "https://www.coveredca.com/enrollment/documents/identity",
  },
  CHAMPVA: {
    title: "Required if you have Medicare or other health insurance",
    instructions: "Send copies of both sides of your applicable insurance cards to VA with the application.",
    source: "https://www.va.gov/family-and-caregiver-benefits/health-and-disability/champva/#supporting-documents-for-your-application",
  },
};

const IMMIGRATION_STATUS_CARDS: Record<string, string> = {
  "U.S. citizen": "a U.S. passport, birth certificate, or Certificate of Naturalization / Citizenship",
  "U.S. national": "a U.S. passport or passport card showing U.S. national status (or eligible U.S. territory birth certificate)",
  "Lawful permanent resident": "a Permanent Resident Card (Green Card, Form I-551)",
  Refugee: "Form I-94 (refugee stamp), Employment Authorization Document (Form I-766), or refugee travel document",
  "Granted asylum": "an asylum approval notice, Form I-94 (asylum stamp), or Employment Authorization Document (Form I-766)",
  "Citizen of Micronesia, the Marshall Islands, or Palau": "a passport from that country and Form I-94 (COFA admission)",
  "Temporary Protected Status (TPS)": "an Employment Authorization Document (Form I-766) or USCIS TPS approval notice (Form I-797)",
  "Deferred Action for Childhood Arrivals (DACA)": "an Employment Authorization Document (Form I-766) or USCIS DACA approval notice (Form I-797)",
  "Paroled into the U.S.": "Form I-94 (parole stamp) or Employment Authorization Document (Form I-766)",
  "Visa or another temporary status": "a valid foreign passport with U.S. visa and Form I-94",
  "An immigration application is pending": "a USCIS receipt/pending notice (Form I-797C) or Employment Authorization Document (Form I-766)",
  "Another immigration status": "a USCIS notice (Form I-797), Form I-94, Employment Authorization Document (Form I-766), or visa",
};

/** Guidance blurb tailored to the care recipient's intake citizenship/immigration status. */
export function immigrationStatusBlurb(
  status: string | null | undefined,
  recipientName?: string | null,
): string | undefined {
  if (!status) return undefined;
  const doc = IMMIGRATION_STATUS_CARDS[status];
  if (!doc) return undefined;
  const subject = recipientName?.trim() || "the care recipient";
  return `You marked in intake that ${subject} has ${status} status, so upload ${doc} here.`;
}

/** The guide for a program's own name for a document, when one matches. */
export function guideFor(name: string, program: string): DocumentGuide | undefined {
  const text = name
    .toLowerCase()
    .replace(/[\u2010-\u2015\u2212]+/g, "-")
    .replace(/_/g, " ")
    .replace(/['’]s\b/g, "");
  // Whole words (or their plurals) only, so "ssi" doesn't match "assistance".
  const has = (k: string) => new RegExp(`(^|[^a-z0-9])${k.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}s?([^a-z0-9]|$)`).test(text);
  // Role-specific Photo IDs match regardless of word order or parentheses (e.g. "Caregiver Photo ID").
  const isPhotoId = DOCUMENT_GUIDES.photo_id.keywords.some(has);
  if (isPhotoId) {
    const hasCaregiver = has("caregiver") || has("provider");
    const hasRecipient = has("recipient") || has("applicant") || has("patient");
    if (hasCaregiver && !hasRecipient) return DOCUMENT_GUIDES.caregiver_photo_id;
    if (hasRecipient && !hasCaregiver) return DOCUMENT_GUIDES.recipient_photo_id;
  }
  // The same "medical certification" means a different form for IHSS than for family leave.
  const preferred = program.startsWith("IHSS") ? "ihss_health_certification" : "pfl_medical_certification";
  const matches = Object.values(DOCUMENT_GUIDES).filter((g) => g.keywords.some(has));
  return matches.find((g) => g.id === preferred) ?? matches[0];
}
