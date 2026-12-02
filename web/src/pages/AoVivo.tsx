import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { postData, postJson, useCandidates, useLanceState } from "../api";
import { AddLive } from "../AddLive";
import { EditLive } from "../EditLive";
import { ImportVod } from "../ImportVod";
import { Meter } from "../Meter";
import { Card, Empty, Page, Score } from "../ui";

function langs(s: { spoken_lang: string | null; caption_lang: string | null }) {
  const sp = s.spoken_lang || "pt";
  const cap = s.caption_lang || sp;
  return sp === cap ? `legenda ${cap}` : `${sp} → legenda ${cap}`;
}

type CutState = { state: string; clip_id: number | null; error: string | null };

// cortar agora: o worker da live corta o fim do buffer no proximo ciclo (uns segundos)
function CutNow({ slug, live }: { slug: string; live: boolean }) {
  const [req, setReq] = useState<number | null>(null);
  const [st, setSt] = useState<CutState | null>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    if (req == null) return;
    let alive = true;
    const t = setInterval(async () => {
      const r = await fetch(`/api/cut/${req}`, { credentials: "same-origin", cache: "no-store" });
      if (!alive || !r.ok) return;
      const data = (await r.json()) as CutState;
      setSt(data);
      if (!["pending", "cutting"].includes(data.state)) {
        clearInterval(t);
        setReq(null);
      }
    }, 2000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [req]);

  async function cut() {
    setErr("");
    setSt({ state: "pending", clip_id: null, error: null });
    const r = await postData<{ request: number }>(`/api/streams/${encodeURIComponent(slug)}/cut`, {});
    if (!r.ok || !r.data) {
      setSt(null);
      setErr(r.error || "não deu para pedir");
      return;
    }
    setReq(r.data.request);
  }

  const working = st && ["pending", "cutting"].includes(st.state);
  let note = err;
  if (st?.state === "pending") note = "na fila do próximo ciclo…";
  if (st?.state === "cutting") note = "cortando…";
  if (st?.state === "done") note = `clipe #${st.clip_id} pronto`;
  if (st?.state === "failed") note = st.error || "não saiu clipe";
  if (st?.state === "expired") note = "a live não respondeu a tempo";
  return (
    <span className="flex items-center gap-2">
      {note && (
        <span className={`text-footnote ${st?.state === "failed" || err ? "text-danger" : "text-fg-subtle"}`}>
          {note}
          {st?.state === "done" && (
            <a href="#/clipes" className="ml-1 underline">
              revisar
            </a>
          )}
        </span>
      )}
      <button
        onClick={cut}
        disabled={!live || !!working}
        title={live ? "corta o que acabou de acontecer" : "a live está fora do ar"}
        className="rounded-lg border border-line px-2.5 py-1 text-footnote font-semibold hover:bg-muted disabled:opacity-40"
      >
        Cortar agora
      </button>
    </span>
  );
}

// tira a live da lista; os clipes dela ficam
function RemoveLive({ slug }: { slug: string }) {
  const qc = useQueryClient();
  const [busy, setBusy] = useState(false);
  async function remove() {
    if (!window.confirm(`Parar de acompanhar ${slug}? Os clipes dela continuam guardados.`)) return;
    setBusy(true);
    await postJson(`/api/streams/${encodeURIComponent(slug)}/remove`, {});
    setBusy(false);
    await qc.invalidateQueries({ queryKey: ["state"] });
  }
  return (
    <button
      onClick={remove}
      disabled={busy}
      aria-label={`remover ${slug}`}
      className="rounded-lg px-2 py-1 text-footnote text-fg-subtle hover:bg-muted hover:text-danger disabled:opacity-40"
    >
      remover
    </button>
  );
}

// cor estavel por live, para o avatar com as iniciais
const AVATAR = ["#7c3aed", "#0891b2", "#db2777", "#ca8a04", "#16a34a", "#ea580c"];
function avatarColor(slug: string) {
  let h = 0;
  for (const ch of slug) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return AVATAR[h % AVATAR.length];
}

const ACTIVITY = [
  ["momentos", "Momentos analisados"],
  ["log", "Log"],
] as const;

export function AoVivo() {
  const state = useLanceState();
  // "#/ao-vivo?add" e "#/ao-vivo?vod" (atalhos do Inicio) ja abrem no pedaco certo
  const [adding, setAdding] = useState(() => window.location.hash.endsWith("?add"));
  const [editing, setEditing] = useState<string | null>(null);
  const [activity, setActivity] = useState<"momentos" | "log" | null>("momentos");
  const cands = useCandidates(40);
  const streams = (state.data?.streams || []).filter((s) => s.status === "active");
  const list = cands.data?.candidates || [];
  const logs = state.data?.logs || [];

  useEffect(() => {
    if (window.location.hash.endsWith("?vod")) document.getElementById("vod")?.scrollIntoView({ block: "start" });
  }, []);

  return (
    <Page title="Lives" sub="O lance acompanha cada canal e corta quando a energia sobe.">
      <div className="flex flex-wrap gap-2">
        <button
          onClick={() => setAdding((v) => !v)}
          className="rounded-xl bg-fg px-4 py-2.5 font-semibold text-bg"
          aria-expanded={adding}
        >
          {adding ? "Fechar" : "+ Adicionar live"}
        </button>
        <button
          onClick={() => document.getElementById("vod")?.scrollIntoView({ behavior: "smooth", block: "start" })}
          className="rounded-xl border border-line bg-surface px-4 py-2.5 font-semibold"
        >
          Cortar vídeo antigo
        </button>
      </div>
      {(adding || streams.length === 0) && (
        <Card title="Acompanhar uma live">
          <AddLive />
        </Card>
      )}

      {streams.length === 0 ? (
        <Empty>
          Nenhuma live sendo acompanhada. Cole o link acima, ou veja os{" "}
          <a href="#/inicio" className="underline">
            primeiros passos
          </a>
          .
        </Empty>
      ) : (
        <ul className="space-y-3">
          {streams.map((s) => (
            <li key={s.slug} className="space-y-4 rounded-2xl border border-line bg-surface p-5">
              <div className="flex flex-wrap items-center gap-3">
                <span
                  aria-hidden="true"
                  className="flex size-10 items-center justify-center rounded-full text-body font-bold text-white"
                  style={{ background: avatarColor(s.slug) }}
                >
                  {s.slug.slice(0, 2).toUpperCase()}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <strong className="text-headline">{s.slug}</strong>
                    <span
                      className={`rounded-full px-2.5 py-0.5 text-footnote font-semibold ${
                        s.live ? "bg-live/10 text-live" : "bg-muted text-fg-muted"
                      }`}
                    >
                      {s.live ? "no ar" : "fora do ar"}
                    </span>
                  </div>
                  <span className="text-body text-fg-subtle">
                    {s.platform} · {langs(s)}
                    {s.clip_length ? ` · clipe ${s.clip_length}` : ""}
                    {s.template && s.template !== "default" ? ` · estilo ${s.template}` : ""}
                  </span>
                </div>
                <span className="text-body text-fg-muted">{s.clips} clipes</span>
                <CutNow slug={s.slug} live={s.live} />
                <button
                  onClick={() => setEditing(editing === s.slug ? null : s.slug)}
                  aria-expanded={editing === s.slug}
                  aria-label={`editar ${s.slug}`}
                  className={`rounded-lg border border-line px-3 py-1.5 font-medium ${editing === s.slug ? "bg-muted" : ""}`}
                >
                  Editar
                </button>
                <RemoveLive slug={s.slug} />
              </div>
              <Meter signal={s.signal} candidates={list.filter((c) => c.slug === s.slug)} />
              {editing === s.slug && <EditLive stream={s} onClose={() => setEditing(null)} />}
            </li>
          ))}
        </ul>
      )}

      <section id="vod" className="scroll-mt-6">
        <Card title="Cortar um vídeo que já passou (VOD ou YouTube)">
          <ImportVod />
        </Card>
      </section>

      <section className="space-y-4 rounded-2xl border border-line bg-surface p-5">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="flex-1 text-headline font-semibold">Atividade</h2>
          <div role="tablist" aria-label="O que mostrar" className="flex gap-1 rounded-xl bg-muted p-1">
            {ACTIVITY.map(([id, label]) => (
              <button
                key={id}
                role="tab"
                aria-selected={activity === id}
                onClick={() => setActivity(id)}
                className={`rounded-lg px-3 py-1.5 ${activity === id ? "bg-surface font-semibold" : "text-fg-muted"}`}
              >
                {label}
              </button>
            ))}
          </div>
          <button
            onClick={() => setActivity(activity ? null : "momentos")}
            className="rounded-lg border border-line px-3 py-1.5"
          >
            {activity ? "Recolher" : "Mostrar"}
          </button>
        </div>
        {activity === "momentos" &&
          (list.length === 0 ? (
            <Empty>Nenhum momento ainda. Eles aparecem quando uma live tem um pico de energia.</Empty>
          ) : (
            <ul className="divide-y divide-line">
              {list.map((c) => (
                <li
                  key={c.id}
                  className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 py-2.5 md:grid-cols-[72px_120px_56px_1fr]"
                >
                  <time className="text-fg-subtle">{new Date(c.ts * 1000).toLocaleTimeString("pt-BR")}</time>
                  <span className="font-medium">{c.slug}</span>
                  <span>
                    {c.keep ? <Score value={c.score} /> : <span className="text-fg-subtle">{c.score.toFixed(1)}</span>}
                  </span>
                  <span className={c.keep ? "" : "text-fg-muted"}>
                    {c.why || "sem justificativa"}
                    {c.signals?.cam !== undefined && (
                      <span className="ml-2 text-fg-subtle">webcam {c.signals.cam.toFixed(1)}</span>
                    )}
                  </span>
                </li>
              ))}
            </ul>
          ))}
        {activity === "log" &&
          (!logs.length ? (
            <Empty>Nada no log ainda.</Empty>
          ) : (
            <ul className="max-h-80 space-y-0.5 overflow-y-auto rounded-xl bg-bg p-3 font-mono text-footnote">
              {logs.map((l, i) => (
                <li
                  key={i}
                  className={l.level === "error" ? "text-danger" : l.level === "warn" ? "text-warn" : "text-fg-muted"}
                >
                  <span className="text-fg-subtle">{l.time}</span> {l.slug && <span className="text-fg">[{l.slug}]</span>}{" "}
                  {l.msg}
                </li>
              ))}
            </ul>
          ))}
      </section>
    </Page>
  );
}
