import { useEffect, useState } from "react";
import { Check, Copy, Plug, Smartphone } from "lucide-react";
import { Confirm, Modal } from "./common";
import { request } from "./request";

type Scope = "phone" | "mcp";
type Enrollment = {
  id: string;
  label: string;
  scope: Scope;
  expires: number;
  revoked: number | null;
};
type Setup = { host: string; enrollments: Enrollment[] };
type Action =
  | { action: "host"; host: string }
  | { action: "enroll"; scope: Scope; label: string }
  | { action: "revoke"; id: string };

function CopyField({ label, value, secret = false }: { label: string; value: string; secret?: boolean }) {
  const [hidden, setHidden] = useState(secret);
  const [status, setStatus] = useState("");
  useEffect(() => {
    if (!status) return;
    const timer = window.setTimeout(() => setStatus(""), 4000);
    return () => window.clearTimeout(timer);
  }, [status]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      setStatus("Copied");
    } catch {
      setHidden(false);
      setStatus("Select the text to copy it manually.");
    }
  }

  return (
    <div className="field">
      <div className="connection-line">
        {label}
        {secret && (
          <button className="text-link" onClick={() => setHidden(!hidden)}>
            {hidden ? "Show token" : "Hide token"}
          </button>
        )}
      </div>
      <div className="copy">
        <input
          aria-label={label}
          readOnly
          onFocus={(e) => e.target.select()}
          value={hidden ? "••••••••••••••••" : value}
        />
        <button className="secondary" onClick={copy} aria-label={"Copy " + label}>
          {status === "Copied" ? <Check /> : <Copy />}
          {status === "Copied" ? status : "Copy"}
        </button>
      </div>
      {status && status !== "Copied" && <p role="status">{status}</p>}
    </div>
  );
}

const scopeName = { phone: "iPhone", mcp: "MCP" };

export function Connections({ close }: { close: () => void }) {
  const [setup, setSetup] = useState<Setup>();
  const [scope, setScope] = useState<Scope>("phone");
  const [host, setHost] = useState("");
  const [label, setLabel] = useState("");
  const [token, setToken] = useState("");
  const [revoking, setRevoking] = useState<Enrollment>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function update(action?: Action) {
    setBusy(true);
    setError("");
    try {
      const response = await request(
        "/api/connections",
        action && {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(action),
        },
      );
      const data: Setup & { token?: string; error?: string } = await response.json();
      if (!response.ok) throw new Error(data.error || "Couldn’t update connections.");
      setSetup({ host: data.host, enrollments: data.enrollments });
      setHost(data.host);
      if (action?.action === "enroll") setToken(data.token!);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn’t reach Savour. Try again.");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    void update();
  }, []);

  const phone = scope === "phone";
  const hostSaved = !!setup?.host && setup.host === host.trim();
  return (
    <Modal title="iPhone & MCP" close={close} variant="settings connections" disabled={busy && !!setup}>
      <div className="pad">
        <h2>iPhone &amp; MCP</h2>
        <p>Give each device or agent its own read-only token. Tokens expire after 90 days.</p>
        {!setup && !error && <p role="status">Loading connections…</p>}
        {setup && (
          <>
            {!token && (
              <div className="connection-choice" role="group" aria-label="Connection type">
                {(["phone", "mcp"] as const).map((kind) => (
                  <button
                    key={kind}
                    disabled={busy}
                    aria-pressed={scope === kind}
                    onClick={() => {
                      setScope(kind);
                      setError("");
                      setLabel("");
                      setHost(setup.host);
                    }}
                  >
                    {kind === "phone" ? <Smartphone /> : <Plug />}
                    {scopeName[kind]}
                  </button>
                ))}
              </div>
            )}
            {phone && !token && (
              <>
                <p>
                  Enter this Mac’s full Tailscale hostname. The iPhone needs private HTTPS access to
                  Savour. Saving the name won’t set up routing.
                </p>
                <form
                  className="field"
                  onSubmit={(event) => {
                    event.preventDefault();
                    void update({ action: "host", host: host.trim() });
                  }}
                >
                  <label htmlFor="savour-host">Mac hostname</label>
                  <div className="copy">
                    <input
                      id="savour-host"
                      value={host}
                      onChange={(e) => setHost(e.target.value)}
                      disabled={busy}
                      placeholder="machine.tailnet.ts.net"
                      autoCapitalize="none"
                      spellCheck={false}
                      required
                    />
                    <button className="secondary" disabled={busy || !host.trim() || hostSaved}>
                      {hostSaved ? "Saved" : "Save host"}
                    </button>
                  </div>
                </form>
              </>
            )}
            {!phone && !token && (
              <p>
                Use this endpoint with a local client. For KI’s OpenCode agent or a private
                ChatGPT tunnel, follow services/savour/README.md. The Sites plugin reads a separate library.
              </p>
            )}
            {token && (
              <>
                <h3 role="status">Token for {label}</h3>
                <p>
                  {phone
                    ? "Enter the address and token in Savour on your iPhone."
                    : "Set the endpoint in your MCP client and supply the token as a Bearer credential."}
                  {" "}Copy the token now. You won’t see it again after closing this panel.
                </p>
              </>
            )}
            {(!phone || hostSaved) && (
              <CopyField
                key={scope + setup.host}
                label={phone ? "iPhone address" : "MCP endpoint"}
                value={phone ? "https://" + setup.host : location.origin + "/mcp"}
              />
            )}
            {token ? (
              <>
                <CopyField label="Access token" value={token} secret />
                <div className="actions">
                  <button className="primary" onClick={() => { setToken(""); setLabel(""); }}>
                    Done
                  </button>
                </div>
              </>
            ) : (
              <form
                className="field"
                onSubmit={(event) => {
                  event.preventDefault();
                  void update({ action: "enroll", scope, label: label.trim() });
                }}
              >
                <label htmlFor="savour-label">Connection name</label>
                <div className="copy">
                  <input
                    id="savour-label"
                    placeholder={phone ? "My iPhone" : "KI agent"}
                    disabled={busy}
                    required
                    maxLength={80}
                    value={label}
                    onChange={(e) => setLabel(e.target.value)}
                  />
                  <button className="primary" disabled={busy || !label.trim() || (phone && !hostSaved)}>
                    Create token
                  </button>
                </div>
              </form>
            )}
          </>
        )}
        {error && (
          <p className="error" role="alert">
            {error} {!setup && <button className="text-link" onClick={() => update()}>Try again</button>}
          </p>
        )}
        {setup && !token && (
          <>
            <h3>Connections</h3>
            {!setup.enrollments.length && <p>No connections yet.</p>}
            {setup.enrollments.map((entry) => {
              const expired = entry.expires * 1000 <= Date.now();
              const expiry = new Date(entry.expires * 1000).toLocaleDateString();
              return (
                <div key={entry.id} className="connection-line enrollment">
                  <div>
                    <strong>{entry.label}</strong>
                    <p>
                      {scopeName[entry.scope]} · {entry.revoked ? "Revoked" : expired ? "Expired" : "Expires " + expiry}
                    </p>
                  </div>
                  {!entry.revoked && !expired && (
                    <button
                      className="text-link danger"
                      disabled={busy}
                      onClick={() => setRevoking(entry)}
                    >
                      Revoke
                    </button>
                  )}
                </div>
              );
            })}
          </>
        )}
      </div>
      {revoking && (
        <Confirm
          title="Revoke access?"
          label="Revoke"
          close={() => setRevoking(undefined)}
          confirm={() => {
            setRevoking(undefined);
            void update({ action: "revoke", id: revoking.id });
          }}
        >
          {revoking.label} will lose access to this library. Downloaded recipes will remain on the device.
        </Confirm>
      )}
    </Modal>
  );
}
