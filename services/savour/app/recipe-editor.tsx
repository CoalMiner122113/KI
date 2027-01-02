import { request, sessionExpired } from "./request";
import { useState, useEffect, useRef } from "react";
import { ImagePlus, Plus, X } from "lucide-react";
import {
  inherited,
  levels,
  meals,
  quantity,
  parseQuantity,
  type Library,
  type Recipe,
  type Health,
  type Meal,
} from "@/lib/recipes";
import { Book, Modal, type Save } from "./common";
import { BookEditor } from "./library-settings";

const blank = () => ({ name: "", unit: "", amount: "" });
async function shrink(file: File) {
  const source = await createImageBitmap(file);
  const ratio = Math.min(1, 1600 / Math.max(source.width, source.height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(source.width * ratio));
  canvas.height = Math.max(1, Math.round(source.height * ratio));
  const ctx = canvas.getContext("2d")!;
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(source, 0, 0, canvas.width, canvas.height);
  source.close();
  return new Promise<Blob>((resolve, reject) =>
    canvas.toBlob((b) => (b ? resolve(b) : reject()), "image/jpeg", 0.87),
  );
}
type Props = {
  lib: Library;
  section: string;
  recipe?: Recipe;
  save: Save;
  close: () => void;
  done: (r: Recipe) => void;
};
export function RecipeEditor({ lib, recipe: r, section, save, close, done }: Props) {
  const [title, setTitle] = useState(r?.title || "");
  const [photo, setPhoto] = useState(r?.photo || "");
  const [blob, setBlob] = useState<Blob | null>(null);
  const [processing, setProcessing] = useState(false);
  const [meal, setMeal] = useState<Meal>(r?.meal ?? "Dinner");
  const [health, setHealth] = useState<Health>(r?.health ?? "Balanced");
  const [mealPrep, setPrep] = useState(r?.mealPrep ?? section === "Meal prep");
  const [favorite, setFav] = useState(r?.favorite ?? section === "Favorites");
  const [cookMinutes, setMinutes] = useState(r ? String(r.cookMinutes) : "");
  const [base, setBase] = useState(
    String(r?.baseServings ?? inherited({ meal, mealPrep }, lib.defaults)),
  );
  const [baseEdited, setBaseEdited] = useState(!!r);
  const [override, setOverride] = useState(String(r?.defaultServings ?? ""));
  const [ids, setIds] = useState(
    r?.cookbookIds ?? lib.cookbooks.filter((b) => b.id === section).map((b) => b.id),
  );
  const [tags, setTags] = useState(r?.tags.join(", ") ?? "");
  const [notes, setNotes] = useState(r?.notes ?? "");
  const [ingredients, setIngredients] = useState(
    r?.ingredients.length
      ? r.ingredients.map((i) => ({ ...i, amount: quantity(i.amount), original: i.amount }))
      : [blank()],
  );
  const [steps, setSteps] = useState(r?.steps.length ? r.steps : [""]);
  const [add, setAdd] = useState(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState("");
  const file = useRef<HTMLInputElement>(null);
  const normal = inherited({ meal, mealPrep }, lib.defaults);
  const heading = r ? "Edit recipe" : "Add recipe";
  useEffect(
    () => () => {
      if (photo.startsWith("blob:")) URL.revokeObjectURL(photo);
    },
    [photo],
  );
  useEffect(() => {
    if (!baseEdited) setBase(String(normal));
  }, [baseEdited, normal]);
  async function pick(f: File) {
    setError("");
    setProcessing(true);
    try {
      const b = await shrink(f);
      setBlob(b);
      setPhoto(URL.createObjectURL(b));
    } catch {
      setError("Couldn’t read that image. Try a JPEG, PNG or WebP photo.");
    } finally {
      setProcessing(false);
    }
  }
  function plusIngredient() {
    setIngredients([...ingredients, blank()]);
    requestAnimationFrame(() =>
      document.querySelector<HTMLInputElement>(".amount-" + ingredients.length)?.focus(),
    );
  }
  async function submit() {
    if (pending || processing) return;
    setError("");
    if (!title.trim() || !base || !cookMinutes) {
      setError("Enter a title, cook time and original yield.");
      return;
    }
    const items = ingredients
      .filter((i) => i.name.trim() || i.unit.trim() || i.amount.trim())
      .map((i) => {
        const amount =
          "original" in i && typeof i.original === "number" && quantity(i.original) === i.amount
            ? i.original
            : parseQuantity(i.amount);
        return { amount, name: i.name.trim(), unit: i.unit.trim() };
      });
    if (
      items.some((i) => !i.name || (i.amount !== null && (!Number.isFinite(i.amount) || i.amount <= 0)))
    ) {
      setError(
        "Each ingredient needs a name. Use positive amounts like 1, ½ or 1 1/2, or leave the quantity blank.",
      );
      return;
    }
    setPending(true);
    try {
      let savedPhoto = photo;
      if (blob) {
        const response = await request("/api/photos", {
          method: "POST",
          headers: { "Content-Type": "image/jpeg" },
          body: blob,
        });
        const data = (await response.json()) as { photo: string; error?: string };
        if (!response.ok) throw new Error(data.error);
        savedPhoto = data.photo;
        setPhoto(savedPhoto);
        setBlob(null);
      }
      const saved = await save(
        r ? "update_recipe" : "create_recipe",
        {
          id: r?.id,
          title,
          photo: savedPhoto,
          meal,
          health,
          mealPrep,
          favorite,
          cookMinutes: Number(cookMinutes),
          baseServings: Number(base),
          defaultServings: override ? Number(override) : null,
          ingredients: items,
          steps: steps.map((s) => s.trim()).filter(Boolean),
          notes,
          tags: tags
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean),
          cookbookIds: ids,
        },
        r ? "Recipe updated" : "Recipe added",
      );
      if (saved) done(r ? saved.recipes.find((v) => v.id === r.id)! : saved.recipes[0]);
    } catch (error) {
      setError(error instanceof Error && error.message === sessionExpired
        ? sessionExpired
        : "Couldn’t upload the photo. Try a smaller image.");
    } finally {
      setPending(false);
    }
  }
  return (
    <Modal title={heading} variant="editor" close={close} disabled={pending}>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void submit();
        }}
      >
        <div className="pad">
          <h2>{heading}</h2>
          <div className="intro">
            <div className="photo-picker">
              <input
                ref={file}
                hidden
                type="file"
                accept="image/jpeg,image/png,image/webp,image/avif"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) void pick(f);
                  e.target.value = "";
                }}
              />
              <button
                className="choose-photo"
                type="button"
                onClick={() => file.current?.click()}
                aria-label={photo ? "Replace photo" : "Add photo"}
              >
                {photo ? (
                  <img src={photo} alt="Recipe" />
                ) : (
                  <>
                    <ImagePlus />
                    {processing ? "Loading…" : "Add photo"}
                  </>
                )}
              </button>
              {photo && (
                <button
                  type="button"
                  className="icon"
                  aria-label="Remove photo"
                  onClick={() => {
                    setPhoto("");
                    setBlob(null);
                  }}
                >
                  <X />
                </button>
              )}
            </div>
            <div className="intro-input">
              <label className="field">
                Recipe name
                <input
                  required
                  maxLength={140}
                  value={title}
                  placeholder="e.g. Lemon herb chicken"
                  onChange={(e) => setTitle(e.target.value)}
                />
              </label>
              <div className="toggles">
                <label>
                  <input
                    type="checkbox"
                    checked={mealPrep}
                    onChange={(e) => setPrep(e.target.checked)}
                  />
                  Meal prep
                </label>
                <label>
                  <input type="checkbox" checked={favorite} onChange={(e) => setFav(e.target.checked)} />
                  Favorite
                </label>
              </div>
            </div>
          </div>
          <div className="trio">
            <label className="field">
              Cook time (min)
              <input
                type="number"
                required
                min={0}
                max={10080}
                placeholder="30"
                value={cookMinutes}
                onChange={(e) => setMinutes(e.target.value)}
              />
            </label>
            <label className="field">
              Meal type
              <select value={meal} onChange={(e) => setMeal(e.target.value as Meal)}>
                {meals.map((m) => (
                  <option key={m}>{m}</option>
                ))}
              </select>
            </label>
            <label className="field">
              Healthiness
              <select value={health} onChange={(e) => setHealth(e.target.value as Health)}>
                {levels.map((m) => (
                  <option key={m}>{m}</option>
                ))}
              </select>
            </label>
          </div>
          <div className="yield">
            <label className="field">
              Original servings
              <input
                type="number"
                required
                min={1}
                max={999}
                value={base}
                onChange={(e) => {
                  setBase(e.target.value);
                  setBaseEdited(true);
                }}
              />
            </label>
            <label className="field">
              Default servings
              <input
                type="number"
                min={1}
                max={999}
                placeholder={(mealPrep ? "Meal prep" : "Use settings") + " (" + normal + ")"}
                value={override}
                onChange={(e) => setOverride(e.target.value)}
              />
            </label>
            <small>
              Enter ingredients for the original servings. Leave the default blank to follow your
              settings.
            </small>
          </div>
          <div className="field">
            Cookbooks
            <div className="options">
              {lib.cookbooks.map((b) => (
                <button
                  type="button"
                  key={b.id}
                  aria-pressed={ids.includes(b.id)}
                  onClick={() =>
                    setIds(ids.includes(b.id) ? ids.filter((k) => k !== b.id) : [...ids, b.id])
                  }
                >
                  <Book color={b.color} />
                  {b.name}
                </button>
              ))}
              <button type="button" onClick={() => setAdd(true)}>
                <Plus />
                New cookbook
              </button>
            </div>
          </div>
          <h3>Ingredients</h3>
          {ingredients.map((i, k) => (
            <div key={k} className="ingredient-input">
              {(["amount", "unit", "name"] as const).map((prop, index) => (
                <input
                  key={prop}
                  className={prop + "-" + k}
                  aria-label={["Quantity", "Unit", "Ingredient"][index] + " " + (k + 1)}
                  maxLength={[24, 40, 240][index]}
                  placeholder={["Qty", "Unit", "Ingredient"][index]}
                  value={i[prop]}
                  onChange={(e) =>
                    setIngredients(
                      ingredients.map((v, j) => (j === k ? { ...v, [prop]: e.target.value } : v)),
                    )
                  }
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      e.preventDefault();
                      if (prop === "name" && k === ingredients.length - 1) plusIngredient();
                    }
                  }}
                />
              ))}
              <button
                type="button"
                className="icon"
                aria-label={"Remove ingredient " + (k + 1)}
                onClick={() => setIngredients(ingredients.filter((_, j) => j !== k))}
              >
                <X />
              </button>
            </div>
          ))}
          <button className="text-link" type="button" onClick={plusIngredient}>
            <Plus />
            Add ingredient
          </button>
          <h3>Method</h3>
          {steps.map((s, k) => (
            <div key={k} className="step-input">
              <b>{k + 1}</b>
              <textarea
                maxLength={3000}
                rows={2}
                value={s}
                aria-label={"Step " + (k + 1)}
                placeholder="Describe this step…"
                onChange={(e) => setSteps(steps.map((v, j) => (j === k ? e.target.value : v)))}
              />
              <button
                type="button"
                className="icon"
                aria-label={"Remove step " + (k + 1)}
                onClick={() => setSteps(steps.filter((_, j) => j !== k))}
              >
                <X />
              </button>
            </div>
          ))}
          <button className="text-link" type="button" onClick={() => setSteps([...steps, ""])}>
            <Plus />
            Add step
          </button>
          <label className="field">
            Tags
            <input
              placeholder="Vegetarian, high protein, quick"
              value={tags}
              onChange={(e) => setTags(e.target.value)}
            />
          </label>
          <label className="field">
            Notes
            <textarea
              rows={3}
              maxLength={8000}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Tips, substitutions or a link to the original recipe"
            />
          </label>
        </div>
        <footer>
          {error && (
            <div role="alert" className="error">
              {error}
            </div>
          )}
          <div className="actions">
            <button disabled={pending} className="secondary" type="button" onClick={close}>
              Cancel
            </button>
            <button disabled={pending || processing} className="primary">
              {pending ? "Saving…" : "Save recipe"}
            </button>
          </div>
        </footer>
      </form>
      {add && (
        <BookEditor
          save={save}
          close={() => setAdd(false)}
          done={(b) => {
            setIds([...ids, b.id]);
            setAdd(false);
          }}
        />
      )}
    </Modal>
  );
}
