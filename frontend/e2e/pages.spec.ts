import { expect, test } from "@playwright/test";

test("the impact page shows a filing's price reaction", async ({ page }) => {
  await page.goto("/impacto");
  await page.getByRole("group", { name: "Empresa" }).getByRole("button", { name: /PETR4|Petrobras/ }).click();
  await expect(page).toHaveURL(/empresa=PETR4/);
  await expect(page.getByRole("img", { name: /Retorno anormal diário/ })).toBeVisible();
});

test("operations lists the health of every collection", async ({ page }) => {
  await page.goto("/operacao");
  const sources = page.getByRole("list", { name: "Fontes" });
  await expect(sources.getByRole("listitem")).toHaveCount(8);
  await expect(sources).toContainText("Cotações");
  await expect(sources).toContainText(/Em dia|Atrasada|Sem dados/);
});

test("a slash opens the commands without asking anything", async ({ page }) => {
  let asked = false;
  page.on("request", (r) => {
    if (/\/api\/(ask|agent)/.test(r.url())) asked = true;
  });
  await page.goto("/perguntas");
  await page.getByLabel("Pergunta").fill("/");
  await expect(page.getByRole("listbox", { name: "Comandos" })).toBeVisible();
  await expect(page.getByRole("option").first()).toBeVisible();
  expect(asked).toBe(false);
});
