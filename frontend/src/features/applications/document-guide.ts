// What each document programs ask for is, where to get it.
// Links point to official pages only.

export interface DocumentGuide {
  id: string;
  title: string;
  what: string[];
  where: string[];
  example?: { label: string; url: string };
  /** Words in a program's own document names that mean this document. */
  keywords: string[];
}

export const DOCUMENT_GUIDES: Record<string, DocumentGuide> = {
  recipient_photo_id: {
    id: "recipient_photo_id",
    title: "Photo ID (care recipient)",
    what: [
      "A laminated driver's license, state ID card, or passport booklet for the care recipient",
      "Shows a portrait photo, full legal name, date of birth, ID number, home address, and expiration date",
    ],
    where: ["In the wallet of the person you care for, or with their important papers", "A replacement or first ID comes from the DMV"],
    example: { label: "California DMV ID cards", url: "https://www.dmv.ca.gov/portal/driver-licenses-identification-cards/identification-id-cards/" },
    keywords: ["recipient photo id", "care recipient photo id", "recipient id", "care recipient id", "recipient identification", "photo id of recipient"],
  },
  caregiver_photo_id: {
    id: "caregiver_photo_id",
    title: "Photo ID (caregiver)",
    what: [
      "Your laminated driver's license, state ID card, or passport booklet as the caregiver",
      "Shows a portrait photo, your full legal name, date of birth, ID number, home address, and expiration date",
    ],
    where: ["In your wallet", "A replacement or first ID comes from the DMV"],
    example: { label: "California DMV ID cards", url: "https://www.dmv.ca.gov/portal/driver-licenses-identification-cards/identification-id-cards/" },
    keywords: ["caregiver photo id", "provider photo id", "caregiver id", "provider id", "your photo id", "photo id of caregiver"],
  },
  photo_id: {
    id: "photo_id",
    title: "Photo ID",
    what: [
      "A laminated driver's license, state ID card, or passport booklet",
      "Shows a portrait photo, full legal name, date of birth, ID number, home address, and expiration date",
    ],
    where: ["In your wallet, or the wallet of the person you care for", "A replacement or first ID comes from the DMV"],
    example: { label: "California DMV ID cards", url: "https://www.dmv.ca.gov/portal/driver-licenses-identification-cards/identification-id-cards/" },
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
    keywords: ["medi-cal card", "benefits identification", "bic", "medi-cal id", "proof of medi-cal"],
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
    what: [
      "A U.S. passport booklet, stamped birth certificate, Certificate of Naturalization, or Permanent Resident Card (green card)",
      "Shows full legal name, date of birth, official seal or document number, and citizenship or immigration status",
    ],
    where: ["Kept with important papers at home", "Birth certificates come from the county where the person was born"],
    example: { label: "Green card (USCIS)", url: "https://www.uscis.gov/green-card" },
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

/** The guide for a program's own name for a document, when one matches. */
export function guideFor(name: string, program: string): DocumentGuide | undefined {
  const text = name
    .toLowerCase()
    .replace(/[\u2010-\u2015\u2212]+/g, "-")
    .replace(/_/g, " ")
    .replace(/['’]s\b/g, "");
  // Whole words (or their plurals) only, so "ssi" doesn't match "assistance".
  const has = (k: string) => new RegExp(`(^|[^a-z0-9])${k.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}s?([^a-z0-9]|$)`).test(text);
  // Role-specific Photo IDs match regardless of word order or parentheses (e.g. "Photo ID (caregiver)").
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
