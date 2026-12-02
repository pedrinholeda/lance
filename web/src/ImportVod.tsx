import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { postJson, useVods } from "./api";
import type { VodJob } from "./api";

const LABEL: Record<string, string> = {
  "na fila": "na fila",
  baixando: "baixando",
  analisando: "procurando os momentos",
  pronto: "pronto",
  erro: "falhou",
};

function Row({ job, onAct }: { job: VodJob; onAct: (id: string, action: "retry" | "remove") => void }) {
  const pct = Math.round((job.progress || 0) * 100);
  const running = job.status === "baixando" || job.status === "analisando" || job.status === "na fila";
  const small = "rounded-lg border border-line px-2.5 py-1 text-footnote hover:bg-muted";
  return (
    <li className="space-y-1 py-2.5">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <span className="min-w-0 flex-1 truncate font-medium">{job.title || job.url}</span>
        <span className={job.status === "erro" ? "text-danger" : "text-fg-muted"}>
          {LABEL[job.status] || job.status}
          {running && ` · ${pct}%`}
        </span>
        {!running && (
          <span className="flex gap-1.5">
            {job.status === "erro" && (
              <button className={small} onClick={() => onAct(job.id, "retry")}>
                Tentar de novo
              </button>
            )}
            <button className={`${small} text-fg-muted`} onClick={() => onAct(job.id, "remove")}>
              Remover
            </button>
          </span>
        )}
      </div>
      {running && (
        <div className="h-1.5 overflow-hidden rounded-full bg-muted">
          <div className="h-full bg-accent" style={{ width: `${pct}%` }} />
        </div>
      )}
      <p className="text-footnote text-fg-subtle">
        {job.channel && `${job.channel} · `}
        {job.duration ? `${Math.round(job.duration / 60)} min · ` : ""}
        {job.result || `${job.clips} clipe${job.clips === 1 ? "" : "s"}`}
        {job.chat ? " · com o chat gravado" : job.status === "pronto" ? " · sem chat" : ""}
        {job.error && ` · ${job.error}`}
      </p>
    </li>
  );
}

// cortar uma live que ja passou (VOD da Twitch/Kick) ou um video do YouTube
export function ImportVod() {
  const qc = useQueryClient();
  const vods = useVods();
  const [url, setUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");

  async function start() {
    setBusy(true);
    setErr("");
    const r = await postJson("/api/vod", { url: url.trim() });
    setBusy(false);
    if (!r.ok) return setErr(r.error || "não deu para começar");
    setUrl("");
    await qc.invalidateQueries({ queryKey: ["vods"] });
  }

  async function act(id: string, action: "retry" | "remove") {
    if (action === "remove" && !window.confirm("Tirar da lista e apagar o vídeo baixado? Os clipes ficam.")) return;
    setErr("");
    const r = await postJson(`/api/vod/${id}/${action}`, {});
    if (!r.ok) setErr(r.error || "não deu");
    await qc.invalidateQueries({ queryKey: ["vods"] });
  }

  async function removeFailed() {
    const failed = list.filter((j) => j.status === "erro");
    if (!window.confirm(`Tirar da lista as ${failed.length} importações que falharam?`)) return;
    for (const j of failed) await postJson(`/api/vod/${j.id}/remove`, {});
    await qc.invalidateQueries({ queryKey: ["vods"] });
  }

  const list = vods.data?.vods || [];
  const failedCount = list.filter((j) => j.status === "erro").length;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        <input
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && url.trim()) start();
          }}
          placeholder="link da VOD da Twitch ou do vídeo do YouTube"
          aria-label="link da VOD ou do vídeo"
          className="min-w-0 flex-1 rounded-lg border border-line bg-bg px-3 py-2"
        />
        <button
          onClick={start}
          disabled={busy || !url.trim()}
          className="rounded-lg bg-accent px-4 py-2 font-semibold text-[#141414] disabled:opacity-50"
        >
          {busy ? "Começando…" : "Cortar"}
        </button>
      </div>
      {err && <p className="text-danger">{err}</p>}
      <p className="text-footnote text-fg-subtle">
        O lance baixa o vídeo e procura os momentos bem mais rápido que o tempo real. Os clipes caem na Revisão,
        com o mesmo juiz, legenda e marca das lives. Cada candidato custa como na live.
      </p>
      {failedCount > 1 && (
        <button onClick={removeFailed} className="text-footnote text-fg-muted underline">
          Remover as {failedCount} que falharam
        </button>
      )}
      {list.length > 0 && (
        <ul className="divide-y divide-line">
          {list.map((j) => (
            <Row key={j.id} job={j} onAct={act} />
          ))}
        </ul>
      )}
    </div>
  );
}
