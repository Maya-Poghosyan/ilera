export const PROGRAM_DISPLAY_NAMES: Record<string, string> = {
  IHSS: "In-Home Supportive Services (IHSS)",
  "IHSS Provider": "In-Home Supportive Services (IHSS) Provider",
  "VA Caregiver Support": "Veterans Affairs (VA) Caregiver Support",
  CHAMPVA: "Civilian Health and Medical Program of the Department of Veterans Affairs (CHAMPVA)",
  "CFRA / FMLA": "California Family Rights Act (CFRA) / Family and Medical Leave Act (FMLA)",
  PFL: "Paid Family Leave (PFL)",
};

export function programDisplayName(program: string): string {
  return PROGRAM_DISPLAY_NAMES[program] ?? program;
}

export const PROGRAM_BENEFITS: Record<string, string> = {
  "IHSS": "Pays for eligible in-home help with daily care.",
  "Medi-Cal": "Health coverage that can include long-term services and supports.",
  "Medicare": "Health coverage that can help pay for hospital care, medical visits, and prescriptions.",
  "Paid Family Leave": "Replaces part of your wages while you take time away from work to care for a family member.",
  "VA Caregiver Support": "Offers caregiver education and support, and a stipend for some eligible caregivers.",
  "Caregiver Tax Relief": "Tax credits and other tax savings for eligible caregiving expenses.",
};

export const PROGRAM_WEBSITES: Record<string, string> = {
  "IHSS": "https://www.cdss.ca.gov/in-home-supportive-services",
  "Medi-Cal": "https://www.dhcs.ca.gov/services/medi-cal",
  "Medicare": "https://www.medicare.gov",
  "Paid Family Leave": "https://edd.ca.gov/en/disability/paid-family-leave/",
  "VA Caregiver Support": "https://www.caregiver.va.gov",
  "Caregiver Tax Relief": "https://www.irs.gov/publications/p503",
};

export const PROGRAM_BENEFIT_POINTS: Record<string, string[]> = {
  IHSS: [
    "In-home help with personal care, such as bathing and dressing",
    "Help with meals, laundry, and other household tasks",
    "Authorized services can help the recipient stay safely at home",
  ],
  "Medi-Cal": [
    "Health coverage for eligible California residents",
    "Coverage for medical visits and hospital care",
    "Long-term services and supports may be available",
  ],
  Medicare: [
    "Part A helps cover inpatient hospital care",
    "Part B helps cover doctor visits and outpatient services",
    "Part D helps cover prescription drugs",
  ],
  "Paid Family Leave": [
    "Partial wage replacement while caring for a seriously ill family member",
    "Benefits can help cover time away from work during caregiving",
    "Eligible workers can take benefit time all at once or in separate periods",
  ],
  "VA Caregiver Support": [
    "Training and education for family caregivers",
    "Peer support and help navigating VA caregiver services",
    "A monthly stipend may be available to eligible primary family caregivers",
  ],
  "Caregiver Tax Relief": [
    "A tax credit may help offset eligible dependent care expenses",
    "Qualifying care costs may include care for a spouse or dependent who needs assistance",
    "Employer dependent care benefits may reduce taxable income when eligible",
  ],
};
