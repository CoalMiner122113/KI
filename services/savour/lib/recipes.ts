export const meals = ["Breakfast", "Lunch", "Dinner", "Snack", "Side", "Dessert"] as const;
export const levels = ["Healthy", "Balanced", "Indulgent"] as const;
export const colors = {
  sage: "#7e9b76",
  orange: "#e8935f",
  blue: "#7999c5",
  pink: "#d28592",
  gold: "#dfac46",
  violet: "#a58bc5",
  teal: "#54a29e",
  red: "#ce6352",
};
export type Meal = (typeof meals)[number];
export type Health = (typeof levels)[number];
export type Color = keyof typeof colors;
export type Cookbook = { id: string; name: string; color: Color };
export type Ingredient = { amount: number | null; unit: string; name: string };
export type Defaults = { regular: number; mealPrep: number; byMeal: Partial<Record<Meal, number>> };
export type Recipe = {
  id: string;
  title: string;
  photo: string;
  meal: Meal;
  cookMinutes: number;
  health: Health;
  mealPrep: boolean;
  favorite: boolean;
  baseServings: number;
  defaultServings: number | null;
  ingredients: Ingredient[];
  steps: string[];
  tags: string[];
  cookbookIds: string[];
  notes: string;
  created: number;
  updated: number;
};
export type Library = { revision: string; defaults: Defaults; cookbooks: Cookbook[]; recipes: Recipe[] };
export type Filters = {
  query?: string;
  minMinutes?: number;
  maxMinutes?: number;
  health?: Health;
  meal?: Meal;
  favorite?: boolean;
  mealPrep?: boolean;
  cookbookId?: string;
  tag?: string;
};
export type Command = { name: string; arguments: Record<string, unknown> };
export function inherited(r: Pick<Recipe, "mealPrep" | "meal">, defaults: Defaults) {
  return r.mealPrep ? defaults.mealPrep : (defaults.byMeal[r.meal] ?? defaults.regular);
}
export function portions(r: Recipe, defaults: Defaults) {
  return r.defaultServings ?? inherited(r, defaults);
}
export function scale(r: Recipe, count: number) {
  return r.ingredients.map((i) => ({
    ...i,
    amount: i.amount === null ? null : (i.amount * count) / r.baseServings,
  }));
}
export function timeLabel(n: number) {
  if (n < 60) return n + " min";
  return Math.floor(n / 60) + " hr" + (n % 60 ? " " + (n % 60) + " min" : "");
}
export function isSample(r: Recipe) {
  return r.photo === "/recipes/" + r.id + ".webp" && r.updated === r.created;
}
const fractions: Record<string, number> = {
  "½": 1 / 2,
  "⅓": 1 / 3,
  "⅔": 2 / 3,
  "¼": 1 / 4,
  "¾": 3 / 4,
  "⅕": 1 / 5,
  "⅖": 2 / 5,
  "⅗": 3 / 5,
  "⅘": 4 / 5,
  "⅛": 1 / 8,
  "⅜": 3 / 8,
  "⅝": 5 / 8,
  "⅞": 7 / 8,
  "⅙": 1 / 6,
  "⅚": 5 / 6,
};
export function quantity(n: number | null) {
  if (n === null) return "";
  const whole = Math.floor(n);
  if (n === whole) return String(n);
  const fraction = Object.entries(fractions).find(([, f]) => Math.abs(n - whole - f) < 0.00001);
  if (fraction) return (whole || "") + fraction[0];
  return String(Number(n.toFixed(n < 0.01 ? 8 : 2)) || n);
}
export function parseQuantity(text: string): number | null {
  const s = text.trim().replace(",", ".");
  if (!s) return null;
  const last = s.slice(-1);
  if (Object.hasOwn(fractions, last)) return Number(s.slice(0, -1)) + fractions[last];
  const m = s.match(/^(?:(\d+)\s+)?(\d+)\s*\/\s*(\d+)$/);
  if (m) return Number(m[1] || 0) + Number(m[2]) / Number(m[3]);
  return Number(s);
}
function normalize(s: string) {
  return s
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase();
}
export function matches(r: Recipe, f: Filters, books: Cookbook[]) {
  if (
    (f.favorite != null && r.favorite !== f.favorite) ||
    (f.mealPrep != null && r.mealPrep !== f.mealPrep) ||
    (f.cookbookId && !r.cookbookIds.includes(f.cookbookId)) ||
    (f.minMinutes != null && r.cookMinutes < f.minMinutes) ||
    (f.maxMinutes != null && r.cookMinutes > f.maxMinutes) ||
    (f.health && r.health !== f.health) ||
    (f.meal && r.meal !== f.meal) ||
    (f.tag && !r.tags.some((t) => normalize(t) === normalize(f.tag!)))
  )
    return false;
  if (!f.query?.trim()) return true;
  const text = normalize(
    [
      r.title,
      r.meal,
      r.health,
      ...r.ingredients.map((i) => i.name),
      ...r.tags,
      ...books.filter((b) => r.cookbookIds.includes(b.id)).map((b) => b.name),
      r.mealPrep ? "meal prep" : "",
    ].join(" "),
  );
  return normalize(f.query)
    .trim()
    .split(/\s+/)
    .every((term) => text.includes(term));
}
