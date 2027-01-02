import { request, sessionExpired } from "./request";
import { Connections } from "./connections";
import { useEffect, useState, useRef, type ReactNode } from "react";
import { createPortal } from "react-dom";
import {
  BookOpen,
  Heart,
  Plus,
  Search,
  X,
  Menu,
  Settings,
  Clock,
  Leaf,
  Utensils,
  Tags,
  ChevronDown,
  LayoutGrid,
  List,
  Ellipsis,
  ArrowDownWideNarrow,
  Pencil,
  Trash2,
  BookPlus,
  Check,
  SearchX,
  Plug,
} from "lucide-react";
import {
  matches,
  meals,
  levels,
  portions,
  type Library,
  type Recipe,
  type Filters,
} from "@/lib/recipes";
import {
  Book,
  PrepIcon,
  Item,
  Drop,
  Stats,
  Photo,
  HeartButton,
  Confirm,
  Modal,
  type Save,
} from "./common";
import { RecipeEditor } from "./recipe-editor";
import { RecipeDetail } from "./recipe-detail";
import { BookEditor, Organize, Preferences } from "./library-settings";

const sorts = ["Recently added", "Recently updated", "Name A–Z", "Shortest time", "Longest time"];
const sorters = [
  (a: Recipe, b: Recipe) => b.created - a.created,
  (a: Recipe, b: Recipe) => b.updated - a.updated,
  (a: Recipe, b: Recipe) => a.title.localeCompare(b.title),
  (a: Recipe, b: Recipe) => a.cookMinutes - b.cookMinutes,
  (a: Recipe, b: Recipe) => b.cookMinutes - a.cookMinutes,
];
const tabs = ["All recipes", "Favorites", "Meal prep"];
const times = [15, 30, 45, 60, 90];
type Panel =
  | { kind: "create" | "preferences" | "connect" | "book" | "editBook" | "removeBook" | "members" }
  | { kind: "detail" | "edit" | "remove" | "organize"; id: string };

function Filter({
  label,
  icon,
  options,
  value,
  change,
}: {
  label: string;
  icon: ReactNode;
  options: string[];
  value?: string;
  change: (v: string) => void;
}) {
  return (
    <Drop
      label={label + (value ? ", " + value : "")}
      style={"pill" + (value ? " active" : "")}
      trigger={
        <>
          {icon}
          <span>{value || label}</span>
          <ChevronDown />
        </>
      }
    >
      <Item on={() => change("")} checked={!value}>
        Any {label.toLowerCase()}
      </Item>
      {options.map((o) => (
        <Item key={o} on={() => change(o === value ? "" : o)} checked={o === value}>
          {o}
        </Item>
      ))}
    </Drop>
  );
}
function Notice({ message, error, close }: { message: string; error: boolean; close: () => void }) {
  const dialogs = document.querySelectorAll("dialog[open]");
  return createPortal(
    <div role="status" className={"notice" + (error ? " failure" : "")}>
      {!error && <Check />}
      {message}
      <button onClick={close} aria-label="Dismiss">
        <X />
      </button>
    </div>,
    dialogs[dialogs.length - 1] || document.body,
  );
}

export function LibraryApp({ initial }: { initial: Library }) {
  const [lib, setLib] = useState(initial);
  const [section, setSection] = useState(tabs[0]);
  const [q, setQ] = useState("");
  const [filters, setFilters] = useState<Filters>({});
  const [sort, setSort] = useState(0);
  const [list, setList] = useState(false);
  const [panel, setPanel] = useState<Panel | null>(null);
  const [nav, setNav] = useState(false);
  const [notice, setNotice] = useState<{ message: string; error: boolean } | null>(null);
  const search = useRef<HTMLInputElement>(null);
  const busy = useRef(false);
  const { recipes, cookbooks, defaults } = lib;
  const book = cookbooks.find((b) => b.id === section);
  const main = tabs.includes(section) ? section : book?.name || tabs[0];
  const current = panel && "id" in panel ? recipes.find((r) => r.id === panel.id) : undefined;
  const tags = Array.from(new Set(recipes.flatMap((r) => r.tags))).sort();
  const active = Object.values(filters).some(Boolean);
  const selection = {
    ...filters,
    query: q,
    cookbookId: book?.id,
    ...(section === tabs[1] ? { favorite: true } : section === tabs[2] ? { mealPrep: true } : {}),
  };
  const results = recipes.filter((r) => matches(r, selection, cookbooks)).sort(sorters[sort]);
  function clear() {
    setQ("");
    setFilters({});
  }
  function navigate(to: string) {
    setSection(to);
    clear();
    setNav(false);
    window.scrollTo(0, 0);
  }
  function close() {
    setPanel(null);
  }
  function open(p: Panel) {
    setPanel(p);
    setNav(false);
  }
  useEffect(() => {
    if (!notice) return;
    const handle = window.setTimeout(() => setNotice(null), notice.error ? 7000 : 2600);
    return () => window.clearTimeout(handle);
  }, [notice]);
  useEffect(() => {
    function keys(e: KeyboardEvent) {
      if (
        e.key === "/" &&
        !document.querySelector('dialog[open],[role="menu"]') &&
        !["INPUT", "TEXTAREA"].includes((e.target as HTMLElement).tagName)
      ) {
        e.preventDefault();
        search.current?.focus();
      }
    }
    document.addEventListener("keydown", keys);
    setList(localStorage.getItem("savour-view") === "list");
    return () => document.removeEventListener("keydown", keys);
  }, []);
  useEffect(() => {
    if (panel && panel.kind !== "detail") return;
    let cancelled = false;
    async function sync() {
      if (document.hidden || busy.current) return;
      try {
        const res = await request("/api/library", {
          headers: { "X-Library-Revision": lib.revision },
        });
        if (!res.ok || res.status === 204) return;
        const fresh: Library = await res.json();
        if (!cancelled && !busy.current && fresh.revision !== lib.revision) {
          setLib(fresh);
          if (panel?.kind === "detail" && !fresh.recipes.some((r) => r.id === panel.id)) close();
        }
      } catch (error) {
        if (!cancelled && error instanceof Error && error.message === sessionExpired)
          setNotice({ message: sessionExpired, error: true });
      }
    }
    window.addEventListener("focus", sync);
    const timer = setInterval(sync, 20000);
    return () => {
      cancelled = true;
      clearInterval(timer);
      window.removeEventListener("focus", sync);
    };
  }, [lib.revision, panel]);

  const save: Save = async (name, args, message) => {
    if (busy.current) return;
    busy.current = true;
    try {
      const res = await request("/api/library", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ revision: lib.revision, name, arguments: args }),
      });
      const data = (await res.json()) as Library & { error?: string };
      if (!res.ok) throw new Error(data.error || "Couldn’t save changes.");
      setLib(data);
      if (message) setNotice({ message, error: false });
      return data as Library;
    } catch (e) {
      setNotice({
        message: e instanceof Error ? e.message : "Unable to save. Please try again.",
        error: true,
      });
    } finally {
      busy.current = false;
    }
  };
  function favorite(r: Recipe) {
    void save("update_recipe", { id: r.id, favorite: !r.favorite });
  }
  function changeView(asList: boolean) {
    setList(asList);
    localStorage.setItem("savour-view", asList ? "list" : "grid");
  }
  function filter(key: keyof Filters, v: string | number) {
    setFilters((f) => ({ ...f, [key]: v || undefined }));
  }
  const navigation = (
    <nav>
      <button className="brand" aria-label="Savour home" onClick={() => navigate(tabs[0])}>
        <img src="/favicon.svg" alt="" />
        Savour
      </button>
      <div className="sections">
        {tabs.map((tab, i) => (
          <button
            key={tab}
            className={"nav-item" + (tab === section ? " selected" : "")}
            onClick={() => navigate(tab)}
          >
            {[<BookOpen key="all" />, <Heart key="fav" />, <PrepIcon key="prep" />][i]}
            {tab}
            <span className="count">
              {i === 0
                ? recipes.length
                : recipes.filter((r) => (i === 1 ? r.favorite : r.mealPrep)).length}
            </span>
          </button>
        ))}
      </div>
      <div className="books-heading">
        <h2>Cookbooks</h2>
        <button
          className="icon"
          title="New cookbook"
          aria-label="New cookbook"
          onClick={() => open({ kind: "book" })}
        >
          <Plus />
        </button>
      </div>
      <div className="book-list">
        {cookbooks.map((b) => (
          <button
            key={b.id}
            className={"nav-item" + (b.id === section ? " selected" : "")}
            onClick={() => navigate(b.id)}
          >
            <Book color={b.color} />
            <span className="book-name">{b.name}</span>
            <span className="count">{recipes.filter((r) => r.cookbookIds.includes(b.id)).length}</span>
          </button>
        ))}
        {!cookbooks.length && (
          <button className="nav-item" onClick={() => open({ kind: "book" })}>
            <Plus />
            New cookbook
          </button>
        )}
      </div>
      <div className="nav-bottom">
        <img className="sketch" src="/pasta.webp" alt="" />
        <div className="utility">
          <button className="nav-item" onClick={() => open({ kind: "preferences" })}>
            <Settings />
            Settings
          </button>
          <button className="nav-item" onClick={() => open({ kind: "connect" })}>
            <Plug />
            iPhone &amp; MCP
          </button>
        </div>
      </div>
    </nav>
  );
  return (
    <>
      <aside>{navigation}</aside>
      {nav && (
        <Modal variant="nav-drawer" title="Navigation" close={() => setNav(false)}>
          {navigation}
        </Modal>
      )}
      <main>
        <header>
          <button className="mobile-menu icon" aria-label="Menu" onClick={() => setNav(true)}>
            <Menu />
          </button>
          <div className="search">
            <Search />
            <input
              type="search"
              placeholder="Search recipes or ingredients"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              ref={search}
              aria-label="Search recipes or ingredients"
            />
            {q ? (
              <button
                className="icon"
                aria-label="Clear search"
                onClick={() => {
                  setQ("");
                  search.current?.focus();
                }}
              >
                <X />
              </button>
            ) : (
              <kbd>/</kbd>
            )}
          </div>
          <button
            className="primary add"
            onClick={() => open({ kind: "create" })}
            aria-label="Add recipe"
          >
            <Plus />
            <span>Add recipe</span>
          </button>
        </header>
        <div className="collection">
          <div className="heading">
            <h1>{main}</h1>
            {book && (
              <Drop label="Manage cookbook" style="icon" trigger={<Ellipsis />}>
                <Item on={() => open({ kind: "members" })}>
                  <BookPlus />
                  Add or remove recipes
                </Item>
                <Item on={() => open({ kind: "editBook" })}>
                  <Pencil />
                  Edit cookbook
                </Item>
                <Item on={() => open({ kind: "removeBook" })} danger>
                  <Trash2 />
                  Delete cookbook
                </Item>
              </Drop>
            )}
            {(q || active) && (
              <span className="result-count" aria-live="polite">
                {results.length} {results.length === 1 ? "result" : "results"}
              </span>
            )}
          </div>
          <div className="filters">
            <Filter
              label="Cook time"
              icon={<Clock />}
              options={times.map((n) => n + " min or less")}
              value={filters.maxMinutes ? filters.maxMinutes + " min or less" : ""}
              change={(v) => filter("maxMinutes", parseInt(v))}
            />
            <Filter
              label="Healthiness"
              icon={<Leaf />}
              options={[...levels]}
              value={filters.health}
              change={(v) => filter("health", v)}
            />
            <Filter
              label="Meal type"
              icon={<Utensils />}
              options={[...meals]}
              value={filters.meal}
              change={(v) => filter("meal", v)}
            />
            {tags.length > 0 && (
              <Filter
                label="Tags"
                icon={<Tags />}
                options={tags}
                value={filters.tag}
                change={(v) => filter("tag", v)}
              />
            )}
            {active && (
              <button className="text-link" onClick={() => setFilters({})}>
                Clear
              </button>
            )}
          </div>
          <div className="view">
            <Drop
              label={"Sort by " + sorts[sort]}
              style="sort"
              align="end"
              trigger={
                <>
                  <ArrowDownWideNarrow />
                  <span>{sorts[sort]}</span>
                  <ChevronDown />
                </>
              }
            >
              {sorts.map((s, i) => (
                <Item key={s} on={() => setSort(i)} checked={i === sort}>
                  {s}
                </Item>
              ))}
            </Drop>
            <div className="switcher">
              {[false, true].map((v) => (
                <button
                  key={String(v)}
                  className="icon"
                  aria-label={v ? "List view" : "Grid view"}
                  aria-pressed={list === v}
                  onClick={() => changeView(v)}
                >
                  {v ? <List /> : <LayoutGrid />}
                </button>
              ))}
            </div>
          </div>
        </div>
        {results.length ? (
          <div className={list ? "grid list" : "grid"}>
            {results.map((r) => (
              <article key={r.id}>
                <div className="cover">
                  <Photo r={r} />
                  {r.mealPrep && (
                    <span className="prep">
                      <PrepIcon /> Meal prep
                    </span>
                  )}
                </div>
                <HeartButton r={r} toggle={() => favorite(r)} />
                <div className="card-content">
                  <div className="card-title">
                    <h2>
                      <button onClick={() => open({ kind: "detail", id: r.id })}>{r.title}</button>
                    </h2>
                    <Drop
                      label={"Options for " + r.title}
                      style="icon more"
                      align="end"
                      trigger={<Ellipsis />}
                    >
                      <Item on={() => open({ kind: "organize", id: r.id })}>
                        <BookPlus />
                        Add to cookbook
                      </Item>
                      <Item on={() => open({ kind: "edit", id: r.id })}>
                        <Pencil />
                        Edit recipe
                      </Item>
                      <Item on={() => open({ kind: "remove", id: r.id })} danger>
                        <Trash2 />
                        Delete recipe
                      </Item>
                    </Drop>
                  </div>
                  <Stats r={r} count={portions(r, defaults)} />
                </div>
              </article>
            ))}
          </div>
        ) : (
          <div className="empty">
            {active || q ? (
              <>
                <SearchX />
                <h2>No recipes found</h2>
                <p>Try a different ingredient or remove a filter.</p>
                <button className="secondary" onClick={clear}>
                  Clear search and filters
                </button>
              </>
            ) : book ? (
              <>
                <BookOpen />
                <h2>This cookbook is empty</h2>
                <p>Add recipes from your library to get started.</p>
                <button className="secondary" onClick={() => open({ kind: "members" })}>
                  <BookPlus />
                  Choose recipes
                </button>
              </>
            ) : section === tabs[1] ? (
              <>
                <Heart />
                <h2>No favorites yet</h2>
                <p>Tap the heart on a recipe to save it here.</p>
                <button className="secondary" onClick={() => navigate(tabs[0])}>
                  Browse recipes
                </button>
              </>
            ) : (
              <>
                <img src="/pasta.webp" alt="" />
                <h2>{section === tabs[2] ? "No meal prep recipes yet" : "Add your first recipe"}</h2>
                <button className="primary" onClick={() => open({ kind: "create" })}>
                  <Plus />
                  Add recipe
                </button>
              </>
            )}
          </div>
        )}
      </main>
      {(panel?.kind === "create" || panel?.kind === "edit") && (
        <RecipeEditor
          recipe={current}
          lib={lib}
          section={section}
          save={save}
          close={close}
          done={(r) => {
            if (!current) {
              clear();
              if (
                !matches(
                  r,
                  {
                    ...selection,
                    query: "",
                    tag: undefined,
                    minMinutes: undefined,
                    maxMinutes: undefined,
                    health: undefined,
                    meal: undefined,
                  },
                  cookbooks,
                )
              )
                navigate(tabs[0]);
            }
            open({ kind: "detail", id: r.id });
          }}
        />
      )}
      {current && panel?.kind === "detail" && (
        <RecipeDetail
          r={current}
          lib={lib}
          save={save}
          close={close}
          edit={() => open({ kind: "edit", id: current.id })}
          favorite={() => favorite(current)}
          organize={() => open({ kind: "organize", id: current.id })}
          remove={() => open({ kind: "remove", id: current.id })}
        />
      )}
      {current && panel?.kind === "remove" && (
        <Confirm
          title="Delete recipe?"
          close={close}
          confirm={async () => {
            if (await save("delete_recipe", { id: current.id }, "Recipe deleted")) close();
          }}
        >
          This will permanently remove “{current.title}” from your library and every cookbook.
        </Confirm>
      )}
      {(panel?.kind === "book" || panel?.kind === "editBook") && (
        <BookEditor
          book={panel.kind === "editBook" ? book : undefined}
          save={save}
          close={close}
          done={(b) => {
            navigate(b.id);
            close();
          }}
        />
      )}
      {panel?.kind === "removeBook" && book && (
        <Confirm
          title="Delete cookbook?"
          close={close}
          confirm={async () => {
            if (await save("delete_cookbook", { id: book.id }, "Cookbook deleted")) {
              navigate(tabs[0]);
              close();
            }
          }}
        >
          “{book.name}” will be deleted. All its recipes will stay in your library.
        </Confirm>
      )}
      {(panel?.kind === "organize" || panel?.kind === "members") && (
        <Organize lib={lib} recipe={current} book={book} save={save} close={close} />
      )}
      {panel?.kind === "preferences" && <Preferences lib={lib} save={save} close={close} />}
      {panel?.kind === "connect" && <Connections close={close} />}
      {notice && <Notice {...notice} close={() => setNotice(null)} />}
    </>
  );
}
