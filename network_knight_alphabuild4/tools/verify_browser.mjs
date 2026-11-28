// Uses the isolated real-data server from tools/verify_live.py --serve.
// No generated events are injected. Screenshots contain real local evidence and stay ignored.
import { chromium } from "playwright-core";
import fs from "node:fs";
import path from "node:path";
const root = process.cwd();
const credentials = JSON.parse(
  fs.readFileSync(
    path.join(root, "verification-local/browser-login.json"),
    "utf8",
  ),
);
const browser = await chromium.launch({
  headless: true,
  executablePath:
    process.env.NK_CHROME ||
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
});
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
const errors = [];
page.on("pageerror", (e) => errors.push(e.message));
try {
  await page.goto("http://127.0.0.1:8791/");
  await page.getByLabel("Username", { exact: true }).fill(credentials.username);
  await page.getByLabel("Password", { exact: true }).fill(credentials.password);
  await page.getByRole("button", { name: "Sign in", exact: true }).click();
  await page.getByRole("heading", { name: "Overview", exact: true }).waitFor();
  await page.getByText("Retained events", { exact: true }).waitFor();
  for (const name of [
    "Overview",
    "Devices",
    "Event logs",
    "Alerts",
    "Detection rules",
    "Reports",
    "Administration",
  ]) {
    await page.getByRole("button", { name, exact: true }).click();
    await page.getByRole("heading", { name, exact: true }).waitFor();
    if (name === "Devices")
      await page.getByRole("heading", { name: "Enroll a computer" }).waitFor();
    if (name === "Event logs") {
      await page.locator(".event").first().waitFor();
      await page.locator(".event > summary").first().click();
      await page
        .getByRole("button", { name: "This tab’s session", exact: true })
        .click();
      await page
        .getByRole("button", { name: "Start session from zero", exact: true })
        .waitFor();
      await page
        .getByRole("button", { name: "All history", exact: true })
        .click();
    }
    if (name === "Alerts") {
      const button = page
        .getByRole("button", { name: "Inspect evidence", exact: true })
        .first();
      await button.waitFor();
      await button.click();
      await page
        .getByText("AI INVESTIGATION ASSISTANCE", { exact: true })
        .waitFor();
    }
    if (name === "Reports") {
      await page
        .getByRole("button", { name: "Generate report", exact: true })
        .click();
      await page
        .getByRole("heading", {
          name: "Network Knight · Security review",
          exact: true,
        })
        .waitFor();
    }
    await page.screenshot({
      path: path.join(
        root,
        "verification-local",
        name.replaceAll(" ", "-") + ".png",
      ),
      fullPage: true,
    });
  }
  await page.setViewportSize({ width: 390, height: 844 });
  for (const name of ["Overview", "Devices", "Event logs", "Alerts"]) {
    await page.getByRole("button", { name, exact: true }).click();
    await page.getByRole("heading", { name, exact: true }).waitFor();
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > innerWidth + 1,
    );
    if (overflow) throw new Error("Horizontal overflow on mobile: " + name);
  }
  await page.screenshot({
    path: path.join(root, "verification-local/mobile.png"),
    fullPage: true,
  });
  if (errors.length) throw new Error(errors.join("\n"));
  console.log(
    "PASS: 7 authenticated dashboard screens, evidence expansion, session navigation, report generation, 4 mobile layouts; no browser runtime errors.",
  );
} finally {
  await browser.close();
}
