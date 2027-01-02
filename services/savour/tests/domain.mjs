import { test } from "node:test";
import assert from "node:assert/strict";
import { starter } from "../db/starter.ts";
import { apply } from "../db/actions.ts";
import { parseQuantity, quantity, portions, scale, matches } from "../lib/recipes.ts";

test("Mixed numbers and fractions are measured, unspecified quantities are preserved", () => {
  for (const [s, n] of [
    ["", null],
    [" 1 1/2 ", 1.5],
    ["¼", 0.25],
    ["1⅔", 1 + 2 / 3],
    ["0,25", 0.25],
    ["1/3", 1 / 3],
  ]) {
    assert.equal(parseQuantity(s), n);
    assert.equal(parseQuantity(quantity(n)), n);
  }
  assert.ok(!Number.isFinite(parseQuantity("3/0")));
});
test("Defaults adapt by meal and recipe without changing original quantities", () => {
  const lib = starter();
  const chicken = lib.recipes.find((r) => r.id === "chicken");
  const steak = lib.recipes.find((r) => r.id === "steak");
  assert.equal(portions(chicken, lib.defaults), 5);
  assert.equal(portions(steak, lib.defaults), 2);
  const original = structuredClone(chicken.ingredients);
  assert.equal(scale(chicken, 4)[0].amount, 600);
  assert.equal(scale(chicken, 10)[0].amount, 1500);
  assert.equal(scale(chicken, 10).at(-1).amount, null);
  assert.deepEqual(chicken.ingredients, original);
  apply(lib, {
    name: "set_serving_defaults",
    arguments: { byMeal: { Dinner: 3 }, regular: 4, mealPrep: 6 },
  });
  assert.equal(portions(chicken, lib.defaults), 6);
  assert.equal(portions(steak, lib.defaults), 3);
  assert.equal(portions({ ...steak, meal: "Breakfast" }, lib.defaults), 4);
  assert.equal(portions({ ...chicken, defaultServings: 7 }, lib.defaults), 7);
  assert.throws(() => apply(lib, { name: "set_serving_defaults", arguments: { mealPrep: 0 } }));
});
test("Combined filters, including ingredient and tag search", () => {
  const { recipes, cookbooks } = starter();
  const found = recipes.filter((r) =>
    matches(
      r,
      { query: "LEMON rice", tag: "High protein", mealPrep: true, health: "Healthy", maxMinutes: 35 },
      cookbooks,
    ),
  );
  assert.deepEqual(
    found.map((r) => r.id),
    ["chicken"],
  );
});
test("Removing sample recipes keeps edited entries and never exposes a bulk MCP delete", () => {
  const lib = starter();
  apply(lib, { name: "update_recipe", arguments: { id: "chicken", title: "My chicken" } });
  const cmd = { name: "remove_samples", arguments: {} };
  assert.throws(() => apply(lib, cmd, false));
  apply(lib, cmd, true);
  assert.equal(lib.recipes.length, 1);
  assert.equal(lib.recipes[0].title, "My chicken");
});
