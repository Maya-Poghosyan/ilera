import assert from "node:assert/strict";
import test from "node:test";
import { autofillDocuments, guideFor, immigrationStatusBlurb, optionalAutofillDocuments } from "./document-guide.ts";

const PROGRAMS = ["IHSS", "Medi-Cal", "VA Caregiver Support", "CHAMPVA", "Paid Family Leave", "IHSS Provider"];

test("optionalAutofillDocuments never duplicates guides within a program", () => {
  for (const program of PROGRAMS) {
    const guides = autofillDocuments(program);
    const ids = guides.map((g) => g.id);
    assert.equal(new Set(ids).size, ids.length, `Duplicate autofill guide in ${program}`);
  }
});

test("optionalAutofillDocuments excludes Medi-Cal, photo IDs, and compound mandatory items", () => {
  const mandatory = [
    "Recipient Medi-Cal ID or award letter",
    "Care Recipient Photo ID",
    "Caregiver Photo ID",
    "Proof of recipient immigration status (green card) and medical documentation",
  ];
  const optionalIds = optionalAutofillDocuments("IHSS", mandatory).map((g) => g.id);

  assert.ok(!optionalIds.includes("medi_cal_card"));
  assert.ok(!optionalIds.includes("recipient_photo_id"));
  assert.ok(!optionalIds.includes("caregiver_photo_id"));
  // Non-overlapping SSA / Medicare autofill guides remain available.
  assert.deepEqual(optionalIds, ["social_security_card", "medicare_card", "benefit_letter"]);
});

test("optionalAutofillDocuments handles compound 'and' mandatory phrases and Medi-Cal variants", () => {
  const optionalIds = optionalAutofillDocuments("IHSS", [
    "Medi-Cal approval notice and Social Security card",
  ]).map((g) => g.id);

  assert.ok(!optionalIds.includes("medi_cal_card"));
  assert.ok(!optionalIds.includes("social_security_card"));
  assert.equal(guideFor("Medi-Cal coverage letter", "IHSS")?.id, "medi_cal_card");
});

test("immigrationStatusBlurb personalizes with the care recipient's name when provided", () => {
  assert.equal(
    immigrationStatusBlurb("Lawful permanent resident", "Liana Kerobyan"),
    "You marked in intake that Liana Kerobyan has Lawful permanent resident status, so upload a Permanent Resident Card (Green Card, Form I-551) here.",
  );
  assert.equal(
    immigrationStatusBlurb("Lawful permanent resident"),
    "You marked in intake that the care recipient has Lawful permanent resident status, so upload a Permanent Resident Card (Green Card, Form I-551) here.",
  );
});
