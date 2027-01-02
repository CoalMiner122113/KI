import { useState } from "react";
import { Check, Plus, Trash2 } from "lucide-react";
import {
  colors,
  meals,
  isSample,
  type Cookbook,
  type Color,
  type Recipe,
  type Library,
  type Defaults,
} from "@/lib/recipes";
import { Modal, Counter, Book, Photo, Confirm, type Save } from "./common";

type Controls = { save: Save; close: () => void };
export function BookEditor({
  book,
  save,
  close,
  done,
}: Controls & { book?: Cookbook; done: (b: Cookbook) => void }) {
  const [name, setName] = useState(book?.name ?? "");
  const [color, setColor] = useState<Color>(book?.color ?? "sage");
  const title = book ? "Edit cookbook" : "New cookbook";
  return (
    <Modal title={title} close={close} variant="compact">
      <form
        className="pad"
        onSubmit={async (e) => {
          e.preventDefault();
          const saved = await save(
            book ? "update_cookbook" : "create_cookbook",
            { id: book?.id, name: name.trim(), color },
            book ? "Cookbook updated" : "Cookbook created",
          );
          if (saved) done(saved.cookbooks.find((b) => b.name === name.trim())!);
        }}
      >
        <h2>{title}</h2>
        <label className="field">
          Cookbook name
          <input
            required
            placeholder="e.g. Family favorites"
            maxLength={50}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
        </label>
        <div className="field">
          Cover color
          <div className="colors">
            {(Object.keys(colors) as Color[]).map((c) => (
              <button
                type="button"
                aria-pressed={color === c}
                key={c}
                aria-label={c}
                title={c}
                style={{ backgroundColor: colors[c] }}
                onClick={() => setColor(c)}
              >
                {color === c && <Check />}
              </button>
            ))}
          </div>
        </div>
        <div className="actions">
          <button type="button" className="secondary" onClick={close}>
            Cancel
          </button>
          <button className="primary" disabled={!name.trim()}>
            {book ? "Save changes" : "Create cookbook"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
export function Organize({
  lib,
  recipe,
  book,
  save,
  close,
}: Controls & { lib: Library; recipe?: Recipe; book?: Cookbook }) {
  const original = recipe
    ? recipe.cookbookIds
    : lib.recipes.filter((r) => r.cookbookIds.includes(book!.id)).map((r) => r.id);
  const [ids, setIds] = useState(original);
  const [adding, setAdding] = useState(false);
  const [query, setQuery] = useState("");
  const title = recipe ? "Add to cookbook" : "Choose recipes";
  async function submit() {
    const data = recipe
      ? await save("update_recipe", { id: recipe.id, cookbookIds: ids }, "Cookbooks updated")
      : await save(
          "update_cookbook",
          {
            id: book!.id,
            addRecipeIds: ids.filter((id) => !original.includes(id)),
            removeRecipeIds: original.filter((id) => !ids.includes(id)),
          },
          "Cookbook updated",
        );
    if (data) close();
  }
  const options = recipe
    ? lib.cookbooks
    : lib.recipes.filter((r) => r.title.toLowerCase().includes(query.toLowerCase()));
  return (
    <Modal title={title} close={close} variant="compact">
      <div className="pad">
        <h2>{title}</h2>
        <p>{recipe?.title || book?.name}</p>
        {!recipe && (
          <input
            type="search"
            aria-label="Find recipes"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Find recipes"
          />
        )}
        <div className="pick-list">
          {options.map((v) => (
            <label key={v.id}>
              {"color" in v ? (
                <>
                  <Book color={v.color} />
                  {v.name}
                </>
              ) : (
                <>
                  <Photo r={v} />
                  {v.title}
                </>
              )}
              <input
                type="checkbox"
                checked={ids.includes(v.id)}
                onChange={(e) =>
                  setIds(e.target.checked ? [...ids, v.id] : ids.filter((k) => v.id !== k))
                }
              />
            </label>
          ))}
          {!recipe && !options.length && <p>No recipes found.</p>}
        </div>
        {recipe && (
          <button className="text-link" onClick={() => setAdding(true)}>
            <Plus />
            New cookbook
          </button>
        )}
        <div className="actions">
          <button className="secondary" onClick={close}>
            Cancel
          </button>
          <button className="primary" onClick={submit}>
            Save changes
          </button>
        </div>
      </div>
      {adding && (
        <BookEditor
          save={save}
          close={() => setAdding(false)}
          done={(b) => {
            setIds([...ids, b.id]);
            setAdding(false);
          }}
        />
      )}
    </Modal>
  );
}

export function Preferences({ lib, save, close }: Controls & { lib: Library }) {
  const [prefs, setPrefs] = useState<Defaults>(lib.defaults);
  const [removing, setRemoving] = useState(false);
  const [custom, setCustom] = useState(meals.some((m) => lib.defaults.byMeal[m]));
  const samples = lib.recipes.filter(isSample).length;
  return (
    <Modal title="Settings" close={close} variant="settings">
      <div className="pad">
        <h2>Settings</h2>
        <h3>Serving defaults</h3>
        <p>Recipes open at these serving sizes unless you set a default on the recipe itself.</p>
        {(["regular", "mealPrep"] as const).map((key) => (
          <div key={key} className="setting">
            {key === "regular" ? "Regular meals" : "Meal prep"}
            <Counter
              label={key === "regular" ? "regular servings" : "meal prep servings"}
              value={prefs[key]}
              change={(n) => setPrefs({ ...prefs, [key]: n })}
            />
          </div>
        ))}
        <button className="text-link" onClick={() => setCustom(!custom)}>
          {custom ? "Hide meal types" : "Customize by meal type"}
        </button>
        {custom && (
          <div className="custom">
            <p>These overrides apply to regular meals. Leave blank to use the regular default.</p>
            {meals.map((m) => (
              <label key={m}>
                {m}
                <input
                  type="number"
                  min={1}
                  max={999}
                  placeholder={String(prefs.regular)}
                  value={prefs.byMeal[m] ?? ""}
                  onChange={(e) => {
                    const byMeal = { ...prefs.byMeal };
                    if (e.target.value)
                      byMeal[m] = Math.max(1, Math.min(999, Math.floor(Number(e.target.value))));
                    else delete byMeal[m];
                    setPrefs({ ...prefs, byMeal });
                  }}
                />
              </label>
            ))}
          </div>
        )}
        <div className="actions">
          <button className="secondary" onClick={close}>
            Cancel
          </button>
          <button
            className="primary"
            onClick={async () => {
              if (await save("set_serving_defaults", prefs, "Settings saved")) close();
            }}
          >
            Save settings
          </button>
        </div>
        {samples > 0 && (
          <div className="samples">
            <button className="text-link danger" onClick={() => setRemoving(true)}>
              <Trash2 />
              Remove sample recipes
            </button>
          </div>
        )}
      </div>
      {removing && (
        <Confirm
          title="Remove sample recipes?"
          close={() => setRemoving(false)}
          label="Remove"
          confirm={async () => {
            if (await save("remove_samples", {}, "Sample recipes removed")) setRemoving(false);
          }}
        >
          This permanently removes {samples} unedited sample {samples === 1 ? "recipe" : "recipes"}. Your
          own recipes, edited samples and cookbooks will stay.
        </Confirm>
      )}
    </Modal>
  );
}
