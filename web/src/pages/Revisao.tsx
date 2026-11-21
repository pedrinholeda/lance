import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { postJson, useLanceState } from "../api";
import type { Clip, Parts } from "../api";
import { Empty, Page, Score } from "../ui";

const PARTS: (keyof Parts)[] = ["gancho", "momento", "visual", "energia", "ritmo"];

type Done = { id: number; status: "approved" | "rejected" };

function Kbd({ children }: { children: string }) {
  return (
    <kbd className="rounded border border-line bg-muted px-1.5 py-0.5 font-mono text-[11px] text-fg-muted">
      {children}
    </kbd>
  );
}

function Parts({ parts }: { parts: Parts }) {
  const items = PARTS.filter((k) => parts?.[k] !== undefined);
  if (!items.length) return null;
  return (
    <div className="grid grid-cols-5 gap-1.5">
      {items.map((k) => {
        const v = parts[k]!;
        const tone = v >= 7 ? "text-live" : v < 5 ? "text-danger" : "text-fg";
        return (
          <div key={k} className="rounded-lg bg-muted px-2 py-1.5 text-center">
            <div className={`text-[15px] font-bold ${tone}`}>{v}</div>
            <div className="text-[10px] text-fg-subtle">{k}</div>
          </div>
        );
      })}
    </div>
  );
}

function Editor({ clip, onSaved }: { clip: Clip; onSaved: () => void }) {
  const [hook, setHook] = useState(clip.hook || "");
  const [cta, setCta] = useState(clip.cta || "");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  useEffect(() => {
    setHook(clip.hook || "");
    setCta(clip.cta || "");
    setMsg("");
  }, [clip.id, clip.hook, clip.cta]);
  const changed = hook !== (clip.hook || "") || cta !== (clip.cta || "");

  async function save() {
    setBusy(true);
    setMsg("refazendo o vídeo… (sem custo de API)");
    const r = await postJson(`/api/clip/${clip.id}/edit`, {
      hook,
      show_hook: !!hook.trim(),
      cta,
      show_cta: !!cta.trim(),
    });
    setBusy(false);
    setMsg(r.ok ? "pronto" : r.error || "falhou");
    if (r.ok) onSaved();
  }

  if (!clip.editable) {
    return <p className="text-[12px] text-fg-subtle">Clipe de antes da edição de frases: não dá para refazer.</p>;
  }
  return (
    <div className="space-y-2">
      <label className="block">
        <span className="flex justify-between text-[12px] text-fg-muted">
          Gancho na tela <span className="text-fg-subtle">{hook.length}/32</span>
        </span>
        <input
          value={hook}
          onChange={(e) => setHook(e.target.value)}
          maxLength={120}
          className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2"
        />
      </label>
      <label className="block">
        <span className="text-[12px] text-fg-muted">Chamada</span>
        <input
          value={cta}
          onChange={(e) => setCta(e.target.value)}
          maxLength={120}
          placeholder="vazio = sem chamada"
          className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2"
        />
      </label>
      {(changed || msg) && (
        <div className="flex items-center gap-3">
          {changed && (
            <button
              onClick={save}
              disabled={busy}
              className="rounded-lg border border-line px-3 py-1.5 font-semibold disabled:opacity-50"
            >
              salvar e refazer
            </button>
          )}
          <span className="text-[12px] text-fg-subtle">{msg}</span>
        </div>
      )}
    </div>
  );
}

export function Revisao() {
  const state = useLanceState();
  const qc = useQueryClient();
  const queue = useMemo(
    () => (state.data?.clips || []).filter((c) => c.review === "pending" && c.video_url),
    [state.data],
  );
  const [selId, setSelId] = useState<number | null>(null);
  const [done, setDone] = useState<Done | null>(null);
  const video = useRef<HTMLVideoElement>(null);
  const sel = queue.find((c) => c.id === selId) || queue[0] || null;

  async function decide(status: Done["status"] | "pending", id = sel?.id) {
    if (!id) return;
    const next = queue[queue.findIndex((c) => c.id === id) + 1];
    const r = await postJson(`/api/clip/${id}/review`, { status });
    if (!r.ok) return;
    if (status === "pending") {
      setDone(null);
      setSelId(id);
    } else {
      setDone({ id, status });
      setSelId(next?.id ?? null);
    }
    qc.invalidateQueries({ queryKey: ["state"] });
  }

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || e.ctrlKey || e.metaKey || e.altKey) return;
      const v = video.current;
      const key = e.key.toLowerCase();
      if (key === "a") decide("approved");
      else if (key === "r") decide("rejected");
      else if (v && key === "k") v.paused ? v.play() : v.pause();
      else if (v && key === "j") v.currentTime = Math.max(0, v.currentTime - 5);
      else if (v && key === "l") v.currentTime = Math.min(v.duration || 0, v.currentTime + 5);
      else if (v && key === "[") v.currentTime = 0;
      else if (v && key === "]") v.currentTime = Math.max(0, (v.duration || 0) - 2);
      else return;
      e.preventDefault();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const headline =
    queue.length === 0 ? "Nada esperando revisão." : `${queue.length} clipe${queue.length > 1 ? "s" : ""} esperando.`;

  return (
    <Page title="Revisão" sub={headline}>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-fg-subtle">
        <span>
          <Kbd>A</Kbd> aprovar
        </span>
        <span>
          <Kbd>R</Kbd> rejeitar
        </span>
        <span>
          <Kbd>J</Kbd> <Kbd>K</Kbd> <Kbd>L</Kbd> player
        </span>
        <span>
          <Kbd>[</Kbd> <Kbd>]</Kbd> início e fim
        </span>
      </div>

      {done && (
        <div className="flex items-center justify-between rounded-xl border border-line bg-surface px-4 py-2.5">
          <span>
            #{done.id} {done.status === "approved" ? "aprovado" : "rejeitado"} — conta como voto e ensina a nota
            mínima.
          </span>
          <button onClick={() => decide("pending", done.id)} className="font-semibold text-accent-text">
            Desfazer
          </button>
        </div>
      )}

      {!sel ? (
        <Empty>Quando um clipe sair, ele aparece aqui para você aprovar ou rejeitar.</Empty>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[260px_minmax(0,360px)_1fr]">
          <aside className="space-y-1 lg:max-h-[78vh] lg:overflow-y-auto">
            <h2 className="px-1 pb-1 text-[12px] font-semibold text-fg-subtle">Na fila</h2>
            {queue.map((c) => (
              <button
                key={c.id}
                onClick={() => setSelId(c.id)}
                className={`flex w-full items-start gap-2 rounded-lg px-2.5 py-2 text-left ${
                  c.id === sel.id ? "bg-muted" : "hover:bg-muted"
                }`}
              >
                <span className="min-w-0 flex-1">
                  <span className="block truncate font-medium">{c.title || c.hook || `clipe #${c.id}`}</span>
                  <span className="text-[11px] text-fg-subtle">
                    {c.slug} · {c.duration ? `${Math.round(c.duration)}s` : "—"} · {c.when}
                  </span>
                </span>
                <Score value={c.score} />
              </button>
            ))}
          </aside>

          <div>
            <video
              key={sel.id}
              ref={video}
              src={sel.video_url || undefined}
              controls
              autoPlay
              playsInline
              className="aspect-[9/16] w-full rounded-xl bg-black"
            />
          </div>

          <div className="space-y-4">
            <div className="flex items-center gap-2">
              <Score value={sel.score} />
              <span className="font-semibold">{sel.title || "sem título"}</span>
            </div>
            <section className="space-y-2 rounded-xl border border-line bg-surface p-4">
              <h3 className="text-[12px] font-semibold text-fg-subtle">Por que o modelo aprovou</h3>
              <p>{sel.why || "o modelo não deu justificativa"}</p>
              <Parts parts={sel.parts} />
            </section>
            <section className="space-y-2 rounded-xl border border-line bg-surface p-4">
              <h3 className="text-[12px] font-semibold text-fg-subtle">Texto na tela</h3>
              <Editor clip={sel} onSaved={() => qc.invalidateQueries({ queryKey: ["state"] })} />
            </section>
            {sel.caption && (
              <section className="space-y-1 rounded-xl border border-line bg-surface p-4">
                <h3 className="text-[12px] font-semibold text-fg-subtle">Legenda do post</h3>
                <p>{sel.caption}</p>
                {sel.hashtags && <p className="text-[12px] text-info">{sel.hashtags}</p>}
              </section>
            )}
            <p className="text-[12px] text-fg-subtle">
              Aprovar ou rejeitar conta como voto e ensina a nota mínima (lance.py calibrar). Nenhum dos dois gasta
              API.
            </p>
            <div className="flex gap-2">
              <button
                onClick={() => decide("rejected")}
                className="flex-1 rounded-lg border border-line px-4 py-3 font-semibold text-danger"
              >
                Rejeitar <Kbd>R</Kbd>
              </button>
              <button
                onClick={() => decide("approved")}
                className="flex-1 rounded-lg bg-accent px-4 py-3 font-semibold text-[#141414]"
              >
                Aprovar <Kbd>A</Kbd>
              </button>
            </div>
          </div>
        </div>
      )}
    </Page>
  );
}
