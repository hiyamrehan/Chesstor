import { useEffect, useState } from "react";
import { normalizeServer, pingServer, saveServer, serverBase, serverLabel } from "./server";
import { Pressable } from "./ui";

type Status = "checking" | "ok" | "down";

const STATUS_TEXT: Record<Status, string> = { checking: "Checking…", ok: "Connected", down: "Not reachable" };
const STATUS_COLOR: Record<Status, string> = { checking: "var(--muted)", ok: "#8fc79a", down: "#e0a19e" };

/** Shows which laptop the app talks to and lets the player change it without rebuilding the app. */
export default function ServerSetting() {
  const [base, setBase] = useState(serverBase());
  const [status, setStatus] = useState<Status>("checking");
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState("");
  const [invalid, setInvalid] = useState(false);

  useEffect(() => {
    let live = true;
    setStatus("checking");
    void pingServer(base).then((ok) => live && setStatus(ok ? "ok" : "down"));
    return () => { live = false; };
  }, [base]);

  const save = () => {
    try {
      const next = normalizeServer(draft);
      saveServer(next);
      setBase(next);
      setEditing(false);
      setInvalid(false);
    } catch {
      setInvalid(true);
    }
  };

  return (
    <div className="glass server-setting" style={{ padding: "10px 12px", borderRadius: 14, width: "100%", textAlign: "left" }}>
      <div style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 11.5 }}>
        <span style={{ color: "var(--muted)" }}>Server</span>
        <strong style={{ flex: 1, fontWeight: 500, overflow: "hidden", textOverflow: "ellipsis" }}>{serverLabel(base)}</strong>
        <span data-testid="server-status" style={{ color: STATUS_COLOR[status] }}>{STATUS_TEXT[status]}</span>
        {!editing && (
          <button
            type="button"
            onClick={() => { setDraft(base ? serverLabel(base) : ""); setEditing(true); }}
            style={{ background: "none", border: 0, padding: 0, color: "var(--bronze-light)", fontSize: 11.5,
              textDecoration: "underline", textUnderlineOffset: 3 }}
          >
            Change
          </button>
        )}
      </div>
      {editing && (
        <div style={{ display: "flex", gap: 8, marginTop: 8 }}>
          <input
            aria-label="Server address"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter") save(); }}
            placeholder="Laptop IP, e.g. 192.168.1.5"
            inputMode="url"
            autoCapitalize="off"
            autoCorrect="off"
            style={{ flex: 1, minWidth: 0, height: 36, borderRadius: 10, padding: "0 10px", fontSize: 13,
              background: "rgba(255,255,255,.06)", border: "1px solid rgba(255,255,255,.12)", color: "inherit" }}
          />
          <Pressable className="mini-button confirm" onClick={save}>Save</Pressable>
        </div>
      )}
      {editing && (
        <p style={{ margin: "6px 0 0", fontSize: 10.5, color: invalid ? "#e0a19e" : "var(--muted)" }}>
          {invalid ? "That doesn't look like an address." : "Shown in the laptop terminal when the server starts."}
        </p>
      )}
    </div>
  );
}
