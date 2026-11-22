import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { postJson, useLanceState } from "./api";

// cadastrar uma live: o supervisor (lance.py iniciar) comeca a acompanhar sozinho
export function AddLive() {
  const state = useLanceState();
  const qc = useQueryClient();
  const opts = state.data?.options;
  const [url, setUrl] = useState("");
  const [spoken, setSpoken] = useState("");
  const [caption, setCaption] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const langs = Object.entries(opts?.langs || { pt: "português" });

  async function add() {
    setBusy(true);
    setMsg(null);
    const body: Record<string, string> = { url: url.trim() };
    if (spoken) body.spoken_lang = spoken;
    if (caption) body.caption_lang = caption;
    const r = await postJson("/api/streams", body);
    setBusy(false);
    if (!r.ok) return setMsg({ ok: false, text: r.error || "não deu para cadastrar" });
    setUrl("");
    setMsg({ ok: true, text: "cadastrada: o lance começa a acompanhar no próximo ciclo" });
    await qc.invalidateQueries({ queryKey: ["state"] });
    await qc.invalidateQueries({ queryKey: ["setup"] });
  }

  const field = "rounded-lg border border-line bg-bg px-3 py-2";
  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        <input
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && url.trim()) add();
          }}
          placeholder="link da live ou nome do canal da Twitch"
          aria-label="link da live"
          className={`${field} min-w-0 flex-1`}
        />
        <select value={spoken} onChange={(e) => setSpoken(e.target.value)} aria-label="idioma falado" className={field}>
          <option value="">fala: {opts?.langs?.[opts.default_lang] || "padrão"}</option>
          {langs.map(([k, l]) => (
            <option key={k} value={k}>
              fala: {l}
            </option>
          ))}
        </select>
        <select value={caption} onChange={(e) => setCaption(e.target.value)} aria-label="idioma da legenda" className={field}>
          <option value="">legenda: a mesma</option>
          {langs.map(([k, l]) => (
            <option key={k} value={k}>
              legenda: {l}
            </option>
          ))}
        </select>
        <button
          onClick={add}
          disabled={busy || !url.trim()}
          className="rounded-lg bg-accent px-4 py-2 font-semibold text-[#141414] disabled:opacity-50"
        >
          {busy ? "Cadastrando…" : "Adicionar live"}
        </button>
      </div>
      {msg && (
        <p
          role={msg.ok ? "status" : "alert"}
          className={`rounded-lg px-3 py-2 ${msg.ok ? "bg-muted text-fg-muted" : "border border-danger text-danger"}`}
        >
          {msg.text}
        </p>
      )}
    </div>
  );
}
