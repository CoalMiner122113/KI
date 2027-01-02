import { useEffect, useRef, type ReactNode } from "react";
import { Check, ChefHat, Clock, Heart, Minus, Plus, UsersRound, X } from "lucide-react";
import { DropdownMenu as Menu } from "radix-ui";
import { colors, timeLabel, type Color, type Recipe, type Library } from "@/lib/recipes";

export type Save = (
  name: string,
  args: Record<string, unknown>,
  message?: string,
) => Promise<Library | undefined>;
export function Book({ color }: { color: Color }) {
  return (
    <svg className="book" viewBox="0 0 24 24" aria-hidden="true" style={{ color: colors[color] }}>
      <path
        d="M6.2 2.1H19a1 1 0 0 1 1 1v15.7H6.2c-.9 0-1.4.4-1.4 1.1 0 .6.5 1.1 1.4 1.1H20v1.4H6.2A3.2 3.2 0 0 1 3 19.2V5.3a3.2 3.2 0 0 1 3.2-3.2Z"
        fill="currentColor"
      />
      <path d="M6.8 2.1V18.8" stroke="black" opacity=".16" strokeWidth="1.2" />
      <path d="M10 6h6" stroke="#fff" opacity=".85" strokeWidth="1.4" strokeLinecap="round" />
    </svg>
  );
}
export function PrepIcon() {
  return (
    <svg
      viewBox="0 0 24 24"
      className="prep-icon"
      stroke="currentColor"
      strokeWidth="1.8"
      fill="none"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      <rect x="2.5" y="4" width="19" height="16" rx="3.5" />
      <path d="M12.5 4v16m0-8h9" />
    </svg>
  );
}
export function Modal({
  children,
  close,
  title,
  variant = "",
  disabled = false,
}: {
  children: ReactNode;
  close: () => void;
  title: string;
  variant?: string;
  disabled?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      aria-label={title}
      ref={ref}
      className={variant}
      onCancel={(e) => {
        e.preventDefault();
        if (!disabled) close();
      }}
      onClick={(e) => {
        if (e.target === ref.current && !disabled) close();
      }}
    >
      <div className="inside">
        <button className="close icon" aria-label="Close" disabled={disabled} onClick={close}>
          <X />
        </button>
        {children}
      </div>
    </dialog>
  );
}
export function Photo({ r }: { r: Recipe }) {
  return r.photo ? (
    <img className="food" src={r.photo} alt="" loading="lazy" />
  ) : (
    <div className={"no-photo " + r.meal}>
      <ChefHat />
    </div>
  );
}
export function HeartButton({ r, toggle }: { r: Recipe; toggle: () => void }) {
  return (
    <button
      className={"icon heart" + (r.favorite ? " liked" : "")}
      aria-label={(r.favorite ? "Remove from favorites, " : "Add to favorites, ") + r.title}
      aria-pressed={r.favorite}
      title={r.favorite ? "Unfavorite" : "Favorite"}
      onClick={toggle}
    >
      <Heart fill={r.favorite ? "currentColor" : "none"} />
    </button>
  );
}
export function Stats({ r, count }: { r: Recipe; count: number }) {
  return (
    <div className="stats">
      <span>
        <Clock />
        {timeLabel(r.cookMinutes)}
      </span>
      <i />
      <span>
        <UsersRound />
        {count} {count === 1 ? "serving" : "servings"}
      </span>
      <b className={"health " + r.health}>{r.health}</b>
    </div>
  );
}
export function Drop({
  trigger,
  label,
  children,
  align = "start",
  style = "",
}: {
  trigger: ReactNode;
  label: string;
  children: ReactNode;
  align?: "start" | "end";
  style?: string;
}) {
  return (
    <Menu.Root>
      <Menu.Trigger aria-label={label} className={style}>
        {trigger}
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Content
          sideOffset={6}
          align={align}
          collisionPadding={10}
          className="menu"
          onCloseAutoFocus={(e) => {
            if (document.querySelector("dialog[open]")) e.preventDefault();
          }}
        >
          {children}
        </Menu.Content>
      </Menu.Portal>
    </Menu.Root>
  );
}
export function Item({
  on,
  checked,
  children,
  danger = false,
}: {
  on: () => void;
  checked?: boolean;
  children: ReactNode;
  danger?: boolean;
}) {
  return (
    <Menu.Item className={danger ? "danger" : ""} onSelect={on}>
      {children}
      {checked && <Check className="check" />}
    </Menu.Item>
  );
}
export function Counter({
  value,
  change,
  label = "Servings",
}: {
  value: number;
  change: (n: number) => void;
  label?: string;
}) {
  return (
    <div className="counter">
      <button
        type="button"
        aria-label={"Decrease " + label}
        disabled={value <= 1}
        onClick={() => change(value - 1)}
      >
        <Minus />
      </button>
      <input
        type="number"
        min={1}
        max={999}
        aria-label={label}
        value={value || ""}
        onBlur={() => {
          if (!value) change(1);
        }}
        onChange={(e) => change(Math.max(0, Math.min(999, Math.trunc(Number(e.target.value)))))}
      />
      <button
        type="button"
        aria-label={"Increase " + label}
        disabled={value >= 999}
        onClick={() => change(value + 1)}
      >
        <Plus />
      </button>
    </div>
  );
}
export function Confirm({
  title,
  children,
  label = "Delete",
  close,
  confirm,
}: {
  title: string;
  children: ReactNode;
  label?: string;
  close: () => void;
  confirm: () => void;
}) {
  return (
    <Modal title={title} variant="compact" close={close}>
      <div className="pad">
        <h2>{title}</h2>
        <p>{children}</p>
        <div className="actions">
          <button className="secondary" onClick={close}>
            Cancel
          </button>
          <button className="primary" onClick={confirm}>
            {label}
          </button>
        </div>
      </div>
    </Modal>
  );
}
