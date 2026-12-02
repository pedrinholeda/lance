import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { postJson, useLanceState } from "./api";
import type { Stream } from "./api";

// opcoes de uma live ja cadastrada; o worker pega no proximo ciclo, sem reiniciar
export function EditLive({ stream, onClose }: { stream: Stream; onClose: () => void }) {
  const state = useLanceState();
  const qc = useQueryClient();
  const opts = state.data?.options;
  const langs = Object.entries(opts?.langs || { pt: "português" });
  const lengths = Object.entries(opts?.lengths || { padrao: "padrão" });
  const templates = opts?.templates || ["default"];
  const [spoken, setSpoken] = useState(stream.spoken_lang || "");
  const [caption, setCaption] = useState(stream.caption_lang || "");
  const [length, setLength] = useState(stream.clip_length || "padrao");
  const [template, setTemplate] = useState(stream.template || "default");
  const [note, setNote] = useState(stream.note || "");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  async function save() {
    setBusy(true);
    setErr("");
    // o servidor troca todas as opcoes de uma vez: manda todas, vazio = padrao do config
    const r = await postJson(`/api/streams/${encodeURIComponent(stream.slug)}/options`, {
      spoken_lang: spoken,
      caption_lang: caption,
      clip_length: length,
      template,
      note: note.trim(),
    });
    setBusy(false);
    if (!r.ok) return setErr(r.error || "não deu para salvar");
    await qc.invalidateQueries({ queryKey: ["state"] });
    onClose();
  }

  const field = "mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2";
  const label = "text-footnote text-fg-muted";
  return (
    <div className="w-full space-y-3 rounded-xl border border-line bg-surface p-4">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="block">
          <span className={label}>Idioma da fala</span>
          <select value={spoken} onChange={(e) => setSpoken(e.target.value)} className={field}>
            <option value="">padrão ({opts?.langs?.[opts.default_lang] || "português"})</option>
            {langs.map(([k, l]) => (
              <option key={k} value={k}>
                {l}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className={label}>Idioma da legenda</span>
          <select value={caption} onChange={(e) => setCaption(e.target.value)} className={field}>
            <option value="">igual à fala</option>
            {langs.map(([k, l]) => (
              <option key={k} value={k}>
                {l}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className={label}>Duração do clipe</span>
          <select value={length} onChange={(e) => setLength(e.target.value)} className={field}>
            {lengths.map(([k, l]) => (
              <option key={k} value={k}>
                {l}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className={label}>Template</span>
          <select value={template} onChange={(e) => setTemplate(e.target.value)} className={field}>
            {templates.map((t) => (
              <option key={t}>{t}</option>
            ))}
          </select>
        </label>
      </div>
      <label className="block">
        <span className="flex justify-between text-footnote text-fg-muted">
          Sobre o canal (vai para o juiz) <span className="text-fg-subtle">{note.length}/200</span>
        </span>
        <input
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={200}
          placeholder="ex.: GTA RP, humor, o streamer grita muito"
          className={field}
        />
      </label>
      <div className="flex flex-wrap items-center gap-2">
        <button
          onClick={save}
          disabled={busy}
          className="rounded-lg bg-accent px-4 py-2 font-semibold text-[#141414] disabled:opacity-50"
        >
          {busy ? "Salvando…" : "Salvar"}
        </button>
        <button onClick={onClose} className="rounded-lg border border-line px-4 py-2">
          Cancelar
        </button>
        <span className="text-footnote text-fg-subtle">Vale a partir do próximo ciclo. A conta do YouTube fica em Canal.</span>
      </div>
      {err && <p role="alert" className="text-danger">{err}</p>}
    </div>
  );
}
