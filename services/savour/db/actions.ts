import { z } from "zod/v4";
import { meals, levels, colors, matches, isSample, portions, scale } from "../lib/recipes";
import type { Command, Recipe, Library, Cookbook, Color, Defaults } from "../lib/recipes";

const id = z.string().trim().min(1).max(80);
const count = z.int().min(1).max(999);
const name = z.string().trim().min(1).max(140);
const color = z.enum(Object.keys(colors) as [Color, ...Color[]]);
const text = z.string().trim().min(1);
const ingredient = z.strictObject({
  amount: z.number().positive().max(1e7).nullable().describe("Use null for unmeasured ingredients."),
  unit: z.string().trim().max(40).optional(),
  name: text.max(240),
});
const recipe = z.strictObject({
  title: name,
  meal: z.enum(meals),
  cookMinutes: z.int().min(0).max(10080).describe("Total recipe time in minutes."),
  health: z.enum(levels).describe("Personal label chosen by the cook."),
  mealPrep: z.boolean().optional(),
  favorite: z.boolean().optional(),
  baseServings: count.describe("Number of portions the written ingredient quantities make."),
  defaultServings: count
    .nullable()
    .optional()
    .describe("Set an override or null to follow serving preferences."),
  ingredients: z.array(ingredient).max(250),
  steps: z.array(text.max(3000)).max(150),
  tags: z.array(text.max(40)).max(30).optional(),
  cookbookIds: z
    .array(id)
    .max(100)
    .optional()
    .describe("Complete list of cookbook IDs for this recipe."),
  notes: z.string().trim().max(8000).optional(),
});
const filters = z.strictObject({
  query: z.string().max(500).optional(),
  minMinutes: z.int().nonnegative().optional(),
  maxMinutes: z.int().nonnegative().optional(),
  health: z.enum(levels).optional(),
  meal: z.enum(meals).optional(),
  favorite: z.boolean().optional(),
  mealPrep: z.boolean().optional(),
  cookbookId: id.optional(),
  tag: text.optional(),
  offset: z.int().min(0).optional(),
  limit: z.int().min(1).max(100).optional(),
});
const book = z.strictObject({ name: text.max(50), color: color.optional() });
const defaults = z.strictObject({
  regular: count.optional(),
  mealPrep: count.optional(),
  byMeal: z
    .partialRecord(z.enum(meals), count)
    .optional()
    .describe("Replaces all regular meal overrides. Use {} to clear."),
});
const photo = z.string().regex(/^(?:\/api\/photos\/[0-9a-f-]{36}|\/recipes\/[a-z]+\.webp|)$/);
const action = (description: string, schema: z.ZodObject, readOnly = false, destructive = false) => ({
  description,
  schema,
  readOnly,
  destructive,
});
export const tools = {
  list_recipes: action(
    "Search recipes by title, ingredients, tags, cookbook and filters. Returns IDs and summaries, newest first.",
    filters,
    true,
  ),
  get_recipe: action(
    "Read a recipe with original ingredients plus scaled ingredients for a requested serving count or its default.",
    z.strictObject({ id, servings: count.optional() }),
    true,
  ),
  create_recipe: action(
    "Save a new recipe. Specify ingredient amounts at the base yield. Use list_cookbooks to find cookbook IDs.",
    recipe,
  ),
  update_recipe: action(
    "Edit only supplied fields. Arrays replace existing lists. Read the recipe first to preserve other entries.",
    recipe.partial().extend({ id }),
  ),
  delete_recipe: action(
    "Permanently delete a recipe from the library and every cookbook.",
    z.strictObject({ id }),
    false,
    true,
  ),
  list_cookbooks: action("List cookbooks, IDs and recipe counts.", z.strictObject({}), true),
  create_cookbook: action("Create a cookbook.", book),
  update_cookbook: action(
    "Rename or recolor a cookbook, or add and remove member recipes by ID.",
    book
      .partial()
      .extend({
        id,
        addRecipeIds: z.array(id).max(100).optional(),
        removeRecipeIds: z.array(id).max(100).optional(),
      }),
  ),
  delete_cookbook: action(
    "Remove a cookbook while keeping all its recipes.",
    z.strictObject({ id }),
    false,
    true,
  ),
  get_serving_defaults: action(
    "Read serving preferences. Recipe overrides take priority, then meal prep, then meal-specific and regular portions.",
    z.strictObject({}),
    true,
  ),
  set_serving_defaults: action(
    "Change serving preferences for regular meals, meal prep or specific meal types.",
    defaults,
  ),
};
export class Problem extends Error {
  constructor(
    message: string,
    public status = 400,
  ) {
    super(message);
  }
}
function get<T extends { id: string }>(rows: T[], id: string, label: string): T {
  const row = rows.find((r) => r.id === id);
  if (!row) throw new Problem(label + " not found.", 404);
  return row;
}
function unique(arr: string[]) {
  return Array.from(new Set(arr));
}

function summary(r: Recipe, lib: Library) {
  const { id, title, meal, cookMinutes, health, mealPrep, favorite, cookbookIds, tags } = r;
  return {
    id,
    title,
    meal,
    cookMinutes,
    health,
    mealPrep,
    favorite,
    cookbookIds,
    tags,
    servings: portions(r, lib.defaults),
  };
}
function full(r: Recipe, lib: Library, servings = portions(r, lib.defaults)) {
  const { photo, created, updated, ...data } = r;
  return { ...data, servings, scaledIngredients: scale(r, servings) };
}

// Called on a fresh snapshot. Only validated operations can change it.
export function apply(lib: Library, cmd: Command, web = false): { result: unknown; write: boolean } {
  const { name, arguments: args } = cmd;
  if (web && name === "remove_samples") {
    lib.recipes = lib.recipes.filter((r) => !isSample(r));
    return { result: { ok: true }, write: true };
  }
  if (!Object.hasOwn(tools, name)) throw new Problem("Unknown tool.");
  const tool = tools[name as keyof typeof tools];
  const schema =
    web && ["update_recipe", "create_recipe"].includes(name)
      ? tool.schema.extend({ photo: photo.optional() })
      : tool.schema;
  const checked = schema.safeParse(args);
  if (!checked.success) {
    const issue = checked.error.issues[0];
    throw new Problem([issue.path.join(" "), issue.message].filter(Boolean).join(" — "));
  }
  const data = checked.data as Record<string, unknown>;
  const id = data.id as string;
  const now = Date.now();
  let result: unknown;
  switch (name) {
    case "list_recipes": {
      const f = data as z.infer<typeof filters>;
      const found = lib.recipes.filter((r) => matches(r, f, lib.cookbooks));
      const start = f.offset ?? 0;
      result = {
        total: found.length,
        recipes: found.slice(start, start + (f.limit ?? 30)).map((r) => summary(r, lib)),
      };
      break;
    }
    case "get_recipe":
      result = full(get(lib.recipes, id, "Recipe"), lib, data.servings as number | undefined);
      break;
    case "create_recipe":
    case "update_recipe": {
      const old = name === "update_recipe" ? get(lib.recipes, id, "Recipe") : null;
      const r = {
        ...(old ?? {
          id: crypto.randomUUID(),
          created: now,
          photo: "",
          tags: [],
          notes: "",
          favorite: false,
          mealPrep: false,
          cookbookIds: [],
          defaultServings: null,
        }),
        ...data,
        updated: now,
      } as Recipe;
      r.ingredients = r.ingredients.map((i) => ({ ...i, unit: i.unit ?? "" }));
      r.cookbookIds = unique(r.cookbookIds);
      r.cookbookIds.forEach((k) => get(lib.cookbooks, k, "Cookbook"));
      r.tags = unique(r.tags);
      if (new TextEncoder().encode(JSON.stringify(r)).length > 95000)
        throw new Problem("This recipe is too large. Shorten the notes or instructions.");
      if (old) lib.recipes[lib.recipes.indexOf(old)] = r;
      else lib.recipes.unshift(r);
      result = full(r, lib);
      break;
    }
    case "delete_recipe":
      lib.recipes.splice(lib.recipes.indexOf(get(lib.recipes, id, "Recipe")), 1);
      result = { deleted: id };
      break;
    case "list_cookbooks":
      result = lib.cookbooks.map((b) => ({
        ...b,
        count: lib.recipes.filter((r) => r.cookbookIds.includes(b.id)).length,
      }));
      break;
    case "create_cookbook":
    case "update_cookbook": {
      const old = name === "update_cookbook" ? get(lib.cookbooks, id, "Cookbook") : null;
      const b: Cookbook = {
        id: old?.id ?? crypto.randomUUID(),
        name: (data.name as string) ?? old?.name,
        color: (data.color as Color) ?? old?.color ?? "sage",
      };
      if (lib.cookbooks.some((v) => v.id !== b.id && v.name.toLowerCase() === b.name.toLowerCase()))
        throw new Problem("There’s already a cookbook with this name.");
      if (old) lib.cookbooks[lib.cookbooks.indexOf(old)] = b;
      else lib.cookbooks.push(b);
      const add = new Set((data.addRecipeIds as string[]) ?? []);
      const remove = new Set((data.removeRecipeIds as string[]) ?? []);
      for (const k of [...add, ...remove]) {
        const r = get(lib.recipes, k, "Recipe");
        if (add.has(k) && remove.has(k)) throw new Problem("Choose either add or remove for a recipe.");
        r.cookbookIds = add.has(k)
          ? unique([...r.cookbookIds, b.id])
          : r.cookbookIds.filter((v) => v !== b.id);
        r.updated = now;
      }
      result = b;
      break;
    }
    case "delete_cookbook":
      lib.cookbooks.splice(lib.cookbooks.indexOf(get(lib.cookbooks, id, "Cookbook")), 1);
      lib.recipes.forEach((r) => {
        r.cookbookIds = r.cookbookIds.filter((k) => k !== id);
      });
      result = { deleted: id };
      break;
    case "get_serving_defaults":
      result = lib.defaults;
      break;
    case "set_serving_defaults":
      lib.defaults = { ...lib.defaults, ...data } as Defaults;
      result = lib.defaults;
      break;
  }
  return { result, write: !tool.readOnly };
}
