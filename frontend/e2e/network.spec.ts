import { expect, test } from "@playwright/test";

test.beforeEach(async ({ page }) => {
  await page.goto("/rede");
  await expect(page.getByRole("group", { name: /Árvore geradora mínima de \d+ ativos/ })).toBeVisible();
});

test("an asset is selected by clicking its mark or with the keyboard", async ({ page }) => {
  const graph = page.getByRole("group", { name: /Árvore geradora mínima/ });
  // The hit target, a circle bigger than the mark (the label beside it lets clicks through).
  await graph.getByRole("button", { name: /^PETR4/ }).locator("circle").first().click();
  await expect(page).toHaveURL(/ativo=PETR4/);
  await expect(graph.getByRole("button", { name: /^PETR4/ })).toHaveAttribute("aria-pressed", "true");

  await graph.getByRole("button", { name: /^ITUB4/ }).focus();
  await page.keyboard.press("Enter");
  await expect(page).toHaveURL(/ativo=ITUB4/);
});

test("the contagion path runs from Brent to the selected asset", async ({ page }) => {
  await page.goto("/rede?ativo=ITUB4");
  await page.getByRole("group", { name: "Origem do choque" }).getByRole("button", { name: "Brent" }).click();
  await expect(page).toHaveURL(/de=BRENT/);
  const path = page.getByRole("list", { name: "Caminho" });
  await expect(path).toBeVisible();
  const hops = await path.getByRole("listitem").allTextContents();
  expect(hops.join(" ")).toMatch(/BRENT[\s\S]*ITUB4/);
  await expect(page.getByText("Elo mais fraco")).toBeVisible();
});

test("a macro event paints the tree and closes", async ({ page }) => {
  // An event row ("Copom · 04/11/2026 …"), not a graph node or a kind filter.
  const event = page.getByRole("button", { name: /^(Copom|Petróleo|Dólar|Minério|Notícias) · \d\d\/\d\d\/\d{4}/ }).first();
  await event.click();
  await expect(page).toHaveURL(/evento=/);
  await expect(event).toHaveAttribute("aria-current", "true");
  await page.getByRole("button", { name: "fechar evento" }).click();
  await expect(page).not.toHaveURL(/evento=/);
});
