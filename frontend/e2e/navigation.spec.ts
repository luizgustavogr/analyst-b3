import { expect, test } from "@playwright/test";

const TABS = [
  { name: "Perguntas", path: "/perguntas" },
  { name: "Fórum", path: "/forum", heading: "Fórum de dúvidas" },
  { name: "Impacto", path: "/impacto", heading: "Impacto dos fatos relevantes" },
  { name: "Rede", path: "/rede", heading: "Rede do mercado" },
  { name: "Operação", path: "/operacao", heading: "Operação" },
];

test("the home page teaches every tab and each card leads to it", async ({ page }) => {
  await page.goto("/");
  const guide = page.getByRole("region", { name: "Como usar a plataforma?" });
  await expect(guide.getByRole("link")).toHaveText(["Início", "Perguntas", "Fórum", "Impacto", "Rede", "Operação"]);

  await guide.getByRole("link", { name: "Rede" }).click();
  await expect(page).toHaveURL(/\/rede$/);
  await expect(page.getByRole("heading", { level: 1, name: "Rede do mercado" })).toBeVisible();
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
  for (const name of names) expect(name).toMatch(/^(Início|Perguntas|Fórum|Impacto|Rede|Operação)$/);
});
