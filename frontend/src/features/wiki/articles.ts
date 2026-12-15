export interface WikiSection {
  heading: string;
  paragraphs: string[];
  bullets?: string[];
}

export interface WikiArticle {
  slug: string;
  title: string;
  subtitle: string;
  summary: string;
  callout?: { title: string; body: string };
  sections: WikiSection[];
}

export const WIKI_ARTICLES: WikiArticle[] = [
  {
    slug: "ihss-provider",
    title: "What is an IHSS Provider?",
    subtitle: "Who can be paid by California to provide In-Home Supportive Services — including you, the family caregiver.",
    summary: "Learn who qualifies as an IHSS provider, how family caregivers can be paid, and whether you need to name a provider on your initial application.",
    callout: {
      title: "Yes — you (the caregiver) can be the IHSS provider",
      body: "In California, a family member — including an adult child, sibling, relative, friend, or in many cases a spouse or parent — can enroll as the recipient's paid IHSS provider. You do not need a nursing license or medical degree.",
    },
    sections: [
      {
        heading: "What does an IHSS provider do?",
        paragraphs: [
          "An IHSS provider is the person the recipient hires to help with approved daily tasks at home — such as bathing, dressing, meal preparation, housework, medication reminders, or protective supervision.",
          "Once the county approves IHSS hours for the recipient, the state pays the provider directly for the authorized hours they work each month.",
        ],
      },
      {
        heading: "Can a family member or live-in caregiver be the provider?",
        paragraphs: [
          "Yes. Most IHSS providers in California are family caregivers who already care for their loved one.",
        ],
        bullets: [
          "Adult children, relatives, friends, and neighbors can serve as paid IHSS providers.",
          "Spouses and parents of minor children can also qualify as providers under specific IHSS rules when they are unable to work full-time or no other suitable provider is available.",
          "Live-in providers who live in the same home as the recipient may qualify for federal and California income tax exclusion on IHSS wages (IRS Notice 2014-7).",
        ],
      },
      {
        heading: "Do I have to name a provider right now?",
        paragraphs: [
          "No. You can name a provider on this application (form SOC 426A) if you already know who will provide care, or you can skip it for now and name a provider after the county approves the recipient's IHSS hours.",
          "To be paid, any new provider will also complete county provider enrollment (orientation, Live Scan fingerprinting, and form SOC 426).",
        ],
      },
    ],
  },
  {
    slug: "authorized-representative",
    title: "What is an Authorized Representative?",
    subtitle: "When to formally designate someone to sign forms, talk to the county, or manage an application on the recipient's behalf.",
    summary: "Understand the difference between helping a loved one fill out forms and formally naming an authorized representative for IHSS or Medi-Cal.",
    callout: {
      title: "Most caregivers don't need to fill this out",
      body: "Helping your loved one gather documents or fill out forms does not automatically make you their authorized representative. Only complete this section if someone is formally authorized to sign and act on the recipient's behalf.",
    },
    sections: [
      {
        heading: "What can an authorized representative do?",
        paragraphs: [
          "An authorized representative is a person or organization the applicant formally gives legal permission to communicate with the county (IHSS or Medi-Cal), receive official notices, and sign forms on the recipient's behalf.",
        ],
        bullets: [
          "Sign the application or renewal forms if the recipient cannot sign for themselves.",
          "Speak with county social workers or eligibility workers about the case.",
          "Receive copies of county Notices of Action (NOAs) and scheduling letters.",
        ],
      },
      {
        heading: "How is this different from an IHSS provider?",
        paragraphs: [
          "An IHSS provider is the person paid to deliver hands-on care. An authorized representative is someone who helps manage the paperwork and county communications.",
          "Note: In IHSS, a person generally cannot serve as both the recipient's paid provider and the authorized representative who signs timesheets unless specific county exceptions apply (such as a parent of a minor child or a legal conservator).",
        ],
      },
      {
        heading: "When should I say Yes?",
        paragraphs: [
          "Choose Yes if the recipient has a legal guardian or conservator, holds Power of Attorney for benefits, or cannot sign their own forms due to memory loss, dementia, or physical disability and wants someone formally authorized to sign for them.",
          "Otherwise, choose No — the recipient will simply sign their own forms.",
        ],
      },
    ],
  },
  {
    slug: "attending-physician",
    title: "Who is the Attending Physician for IHSS?",
    subtitle: "Which doctor or licensed clinician can sign IHSS medical certification forms (SOC 873 and SOC 821).",
    summary: "Find out who qualifies as an attending physician or licensed health care professional for IHSS and how to prepare their contact details.",
    callout: {
      title: "Start with the doctor who knows their condition best",
      body: "Usually this is the recipient's primary care physician (PCP), neurologist, geriatrician, or psychiatrist — anyone licensed who actively treats them and can verify their need for care or 24-hour supervision.",
    },
    sections: [
      {
        heading: "Who qualifies to sign IHSS medical forms?",
        paragraphs: [
          "For IHSS Health Care Certification (SOC 873) and Protective Supervision Assessment (SOC 821), California accepts a licensed health care professional acting within their scope of practice who is familiar with the recipient's condition:",
        ],
        bullets: [
          "Primary care physician (MD or DO)",
          "Specialist treating the condition (neurologist, psychiatrist, geriatrician, etc.)",
          "Nurse Practitioner (NP) or Physician Assistant (PA)",
          "Licensed clinical psychologist or licensed clinical social worker (for cognitive/mental impairment assessments on SOC 821)",
        ],
      },
      {
        heading: "Why does IHSS ask for their mailing address?",
        paragraphs: [
          "Prefilling the physician's name and clinic address on SOC 821 makes it ready to hand, fax, or mail to their office — or lets the county social worker send it directly if you attach a signed release of information.",
          "If you don't have the clinic address handy right now, you can skip prefilling it and write it in before bringing the form to the doctor's office.",
        ],
      },
    ],
  },
];

export function getWikiArticle(slug: string): WikiArticle | undefined {
  return WIKI_ARTICLES.find((a) => a.slug === slug);
}
