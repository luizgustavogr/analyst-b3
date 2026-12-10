import { expect, test } from "@playwright/test";

const TABS = [
  { name: "Ask", path: "/perguntas" },
  { name: "Forum", path: "/forum", heading: "Q&A forum" },
  { name: "Impact", path: "/impacto", heading: "Impact of material facts" },
  { name: "Network", path: "/rede", heading: "Market network" },
  { name: "Operations", path: "/operacao", heading: "Operations" },
];

test("the home page teaches every tab and each card leads to it", async ({ page }) => {
  await page.goto("/");
  const guide = page.getByRole("region", { name: "How to use the platform" });
  await expect(guide.getByRole("link")).toHaveText(["Home", "Ask", "Forum", "Impact", "Network", "Operations"]);

  await guide.getByRole("link", { name: "Network" }).click();
  await expect(page).toHaveURL(/\/rede$/);
  await expect(page.getByRole("heading", { level: 1, name: "Market network" })).toBeVisible();
});

test("the header reaches every tab, which loads without errors", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("response", (r) => {
    if (r.url().includes("/api/") && r.status() >= 500) errors.push(`${r.status()} ${r.url()}`);
  });
  await page.goto("/");
  for (const tab of TABS) {
    await page.getByRole("navigation").getByRole("link", { name: tab.name, exact: true }).click();
    await expect(page).toHaveURL(new RegExp(`${tab.path}$`));
    if (tab.heading) await expect(page.getByRole("heading", { level: 1, name: tab.heading })).toBeVisible();
  }
  expect(errors).toEqual([]);
});

test("the tabs show only their names, no key hints", async ({ page }) => {
  await page.goto("/operacao");
  // On a phone Início is hidden (the logo leads home), so check names, not the count.
  const names = await page.getByRole("navigation").getByRole("link").allTextContents();
  expect(names.length).toBeGreaterThanOrEqual(5);
  for (const name of names) expect(name).toMatch(/^(Home|Ask|Forum|Impact|Network|Operations)$/);
});

test("English by default; the button beside the theme switches to Portuguese and is remembered", async ({ page }) => {
  await page.goto("/");
  await expect(page.locator("html")).toHaveAttribute("lang", "en");
  await page.getByRole("button", { name: "Mudar para português" }).click();
  await expect(page.locator("html")).toHaveAttribute("lang", "pt-BR");
  const nav = page.getByRole("navigation");
  await expect(nav.getByRole("link", { name: "Perguntas", exact: true })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Como funciona" })).toBeVisible();

  await page.reload();
  await expect(nav.getByRole("link", { name: "Operação", exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Switch to English" }).click();
  await expect(nav.getByRole("link", { name: "Operations", exact: true })).toBeVisible();
});
