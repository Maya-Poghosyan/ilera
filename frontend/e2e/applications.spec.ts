import { expect, test } from "@playwright/test";

import { API, signedInWithCase } from "./helpers";

test("an application can be marked pending, archived, restored, and accepted", async ({ page }) => {
  const caseId = await signedInWithCase(page);
  await page.request.post(`${API}/__e2e/cases/${caseId}/eligible/IHSS`);

  await page.goto("/dashboard/applications");
  await expect(page.getByText(/^IHSS\s*Official website/)).toBeVisible();
  const open = page.getByRole("link", { name: "Open IHSS in a new tab" });
  await expect(open).toHaveAttribute("target", "_blank");
  const openApplication = async () => {
    const href = await open.getAttribute("href");
    expect(href).toBeTruthy();
    await page.goto(href!);
  };
  await openApplication();
  await expect(page.getByRole("heading", { name: "Step 1 of 5: Gather Documents" })).toBeVisible();
  await expect(page.getByText("IHSS", { exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Mandatory documents" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Optional documents for autofill" })).toBeVisible();
  await expect(page.getByRole("button", { name: /^Previous section/ })).toHaveCount(0);
  await page.getByRole("button", { name: "Next section Program-Specific Questions" }).click();
  await expect(page.getByRole("heading", { name: "Step 2 of 5: Program-Specific Questions" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Step 2 of 5: Program-Specific Questions" })).toBeVisible();
  await page.getByRole("button", { name: "Previous section Gather Documents" }).click();
  await expect(page.getByRole("heading", { name: "Step 1 of 5: Gather Documents" })).toBeVisible();

  // Skip ahead to follow-up, where the next step is the status update.
  await page.getByRole("button", { name: "Applications", exact: true }).click();
  expect((await page.request.put(`/api/applications/${caseId}/IHSS/progress`, { data: { stage: "follow_up" } })).ok()).toBe(true);
  await page.reload();
  await openApplication();
  await expect(page.getByRole("heading", { name: "Step 4 of 5: Follow-up Steps" })).toBeVisible();
  await page.getByRole("button", { name: "Next section Update status" }).click();
  await expect(page.getByRole("heading", { name: "Step 5 of 5: Update status" })).toBeVisible();
  await page.getByRole("button", { name: "Previous section Follow-up Steps" }).click();
  await expect(page.getByRole("heading", { name: "Step 4 of 5: Follow-up Steps" })).toBeVisible();
  await page.getByRole("button", { name: "Previous section Review application forms" }).click();
  await expect(page.getByTitle("Filled application forms")).toBeVisible();
  await page.getByRole("button", { name: "Next section Follow-up Steps" }).click();
  await page.getByRole("button", { name: "Next section Update status" }).click();
  await page.getByRole("button", { name: "Mark pending determination" }).click();
  await expect(page.getByRole("heading", { name: "Program Applications" })).toBeVisible();

  await openApplication();
  await expect(page.getByRole("heading", { name: "Step 5 of 5: Update status" })).toBeVisible();
  await expect(page.getByText("Pending determination", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Archive application" }).click();
  const archived = page.getByRole("button", { name: /^Archived/ });
  await expect(archived).toHaveAttribute("aria-expanded", "true");
  await expect(page.locator("#applications-likely")).toHaveText("No likely matches.");
  await archived.click();
  await expect(open).toHaveCount(0);
  await archived.click();
  await openApplication();
  await page.getByRole("button", { name: "Restore application" }).click();
  await expect(page.locator("#applications-archived")).toHaveCount(0);
  await expect(page.getByRole("link", { name: /Official website for IHSS/ })).toHaveAttribute("href", /cdss\.ca\.gov/);
  await openApplication();
  await expect(page.getByText("Pending determination", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Mark approved" }).click();
  await page.getByLabel("Approval date (optional)").fill("2026-10-28");
  await page.getByLabel("Next renewal or review deadline (optional)").fill("2027-10-28");
  await page.getByRole("button", { name: "Save approval" }).click();
  await expect(page.getByText(/^IHSS \(approved\)\s*Official website/)).toBeVisible();
  await openApplication();
  await page.getByRole("link", { name: "View records" }).click();
  await expect(page.getByText("IHSS", { exact: true })).toBeVisible();
});
