import { useState } from "react";
import { BookPlus, Pencil, RotateCcw, Trash2 } from "lucide-react";
import { portions, inherited, scale, quantity, type Recipe, type Library } from "@/lib/recipes";
import { Book, Counter, HeartButton, Modal, Photo, PrepIcon, Stats, type Save } from "./common";

export function RecipeDetail({
  r,
  lib,
  save,
  close,
  edit,
  favorite,
  organize,
  remove,
}: {
  r: Recipe;
  lib: Library;
  save: Save;
  close: () => void;
  edit: () => void;
  favorite: () => void;
  organize: () => void;
  remove: () => void;
}) {
  const start = portions(r, lib.defaults);
  const [count, setCount] = useState(start);
  const [done, setDone] = useState<number[]>([]);
  const servings = count || 1;
  const books = lib.cookbooks.filter((b) => r.cookbookIds.includes(b.id));
  async function set(value: number | null) {
    if (await save("update_recipe", { id: r.id, defaultServings: value }, "Serving default saved"))
      setCount(value ?? inherited(r, lib.defaults));
  }
  return (
    <Modal title={r.title} close={close} variant="detail">
      <div className="hero">
        <Photo r={r} />
        <HeartButton r={r} toggle={favorite} />
        {r.mealPrep && (
          <span className="prep">
            <PrepIcon /> Meal prep
          </span>
        )}
      </div>
      <div className="pad">
        <div className="eyebrow">{[r.meal, ...r.tags].join("  ·  ")}</div>
        <h2>{r.title}</h2>
        <Stats r={r} count={servings} />
        <div className="tools">
          <button className="secondary" onClick={edit}>
            <Pencil />
            Edit recipe
          </button>
          <button className="secondary" onClick={organize}>
            <BookPlus />
            {books.length ? "Cookbooks (" + books.length + ")" : "Add to cookbook"}
          </button>
          <button
            className="icon danger"
            title="Delete recipe"
            aria-label="Delete recipe"
            onClick={remove}
          >
            <Trash2 />
          </button>
        </div>
        {books.length > 0 && (
          <div className="belongs">
            {books.map((b) => (
              <button key={b.id} onClick={organize}>
                <Book color={b.color} />
                {b.name}
              </button>
            ))}
          </div>
        )}
        <div className="portion-box">
          <div>
            <strong>Servings</strong>
            <small>
              {r.defaultServings
                ? "Recipe"
                : r.mealPrep
                  ? "Meal prep"
                  : lib.defaults.byMeal[r.meal]
                    ? r.meal
                    : "Regular"}{" "}
              default · {start}
            </small>
          </div>
          <Counter value={count} change={setCount} />
          {servings !== start ? (
            <div className="adjust">
              <button className="text-link" onClick={() => setCount(start)}>
                <RotateCcw />
                Reset
              </button>
              <button className="text-link" onClick={() => set(servings)}>
                Set as recipe default
              </button>
            </div>
          ) : r.defaultServings ? (
            <div className="adjust">
              <button className="text-link" onClick={() => set(null)}>
                Use serving settings ({inherited(r, lib.defaults)})
              </button>
            </div>
          ) : null}
        </div>
        <div className="instructions">
          <section>
            <h3>Ingredients</h3>
            {r.ingredients.length === 0 && <p>No ingredients added.</p>}
            {scale(r, servings).map((i, k) => (
              <label key={k} className="ingredient">
                <input
                  type="checkbox"
                  checked={done.includes(k)}
                  onChange={(e) =>
                    setDone(e.target.checked ? [...done, k] : done.filter((n) => n !== k))
                  }
                />
                <span>
                  <strong>
                    {quantity(i.amount)} {i.unit}
                  </strong>{" "}
                  {i.name}
                </span>
              </label>
            ))}
          </section>
          <section>
            <h3>Method</h3>
            {r.steps.length === 0 && <p>No steps added.</p>}
            {r.steps.map((s, i) => (
              <div className="step" key={i}>
                <b>{i + 1}</b>
                <span>{s}</span>
              </div>
            ))}
          </section>
        </div>
        {r.notes && (
          <section className="notes">
            <h3>Notes</h3>
            <p>{r.notes}</p>
          </section>
        )}
      </div>
    </Modal>
  );
}
