import { createRoot } from "react-dom/client";
import { LibraryApp } from "./library-app";
import { request, sessionExpired } from "./request";
import "./globals.css";

async function openLibrary() {
  const key = new URLSearchParams(location.hash.slice(1)).get("key");
  if (location.hash) history.replaceState(null, "", location.pathname + location.search);
  const root = createRoot(document.getElementById("root")!);
  try {
    if (key !== null) {
      const session = await request("/api/session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key }),
      });
      if (!session.ok) throw new Error(sessionExpired);
    }
    const library = await request("/api/library");
    if (!library.ok) throw new Error();
    root.render(<LibraryApp initial={await library.json()} />);
  } catch (error) {
    const expired = error instanceof Error && error.message === sessionExpired;
    root.render(
      <div className="empty pad" role="alert">
        <img src="/pasta.webp" alt="" />
        <h2>Couldn’t open Savour</h2>
        <p>{expired ? sessionExpired : "Check that Savour is running in KI, then try again."}</p>
        {!expired && <button className="primary" onClick={() => location.reload()}>Try again</button>}
      </div>,
    );
  }
}
void openLibrary();
