import { useEffect, useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { postData, postJson, useCandidates, useLanceState } from "../api";
import { AddLive } from "../AddLive";
import { EditLive } from "../EditLive";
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
        <span className={`text-[12px] ${st?.state === "failed" || err ? "text-danger" : "text-fg-subtle"}`}>
          {note}
          {st?.state === "done" && (
            <a href="#/revisao" className="ml-1 underline">
              revisar
            </a>
          )}
        </span>
      )}
      <button
        onClick={cut}
        disabled={!live || !!working}
        title={live ? "corta o que acabou de acontecer" : "a live está fora do ar"}
        className="rounded-lg border border-line px-2.5 py-1 text-[12px] font-semibold hover:bg-muted disabled:opacity-40"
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
      className="rounded-lg px-2 py-1 text-[12px] text-fg-subtle hover:bg-muted hover:text-danger disabled:opacity-40"
    >
      remover
    </button>
  );
}

export function AoVivo() {
  const state = useLanceState();
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState<string | null>(null);
  const cands = useCandidates(40);
  const streams = (state.data?.streams || []).filter((s) => s.status === "active");
  const list = cands.data?.candidates || [];

  return (
    <Page title="Ao vivo" sub="Cada live é um canal: o sinal, os candidatos e o que o juiz decidiu.">
      <Card
        title="Canais"
        right={
          streams.length > 0 && (
            <button
              onClick={() => setAdding((v) => !v)}
              className="rounded-lg border border-line px-2.5 py-1 text-[12px] font-semibold hover:bg-muted"
            >
              {adding ? "fechar" : "+ adicionar live"}
            </button>
          )
        }
      >
        {adding && streams.length > 0 && (
          <div className="mb-4 border-b border-line pb-4">
            <AddLive />
          </div>
        )}
        {streams.length === 0 ? (
          <div className="space-y-3">
            <p className="text-fg-subtle">
              Nenhuma live sendo acompanhada. Cole o link abaixo, ou veja os{" "}
              <a href="#/inicio" className="underline">
                primeiros passos
              </a>
              .
            </p>
            <AddLive />
          </div>
        ) : (
          <ul className="divide-y divide-line">
            {streams.map((s) => (
              <li key={s.slug} className="flex flex-wrap items-center gap-3 py-3">
                <span
                  className={`size-2 rounded-full ${s.live ? "bg-live" : "bg-fg-subtle"}`}
                  aria-label={s.live ? "no ar" : "fora do ar"}
                />
                <span className="font-semibold">{s.slug}</span>
                <span className="text-fg-subtle">
                  {langs(s)}
                  {s.clip_length ? ` · ${s.clip_length}` : ""}
                  {s.template && s.template !== "default" ? ` · ${s.template}` : ""}
                </span>
                <span className="ml-auto text-fg-muted">{s.clips} clipes</span>
                <CutNow slug={s.slug} live={s.live} />
                <button
                  onClick={() => setEditing(editing === s.slug ? null : s.slug)}
                  aria-label={`editar ${s.slug}`}
                  className="rounded-lg px-2 py-1 text-[12px] text-fg-subtle hover:bg-muted hover:text-fg"
                >
                  editar
                </button>
                <RemoveLive slug={s.slug} />
                {editing === s.slug && <EditLive stream={s} onClose={() => setEditing(null)} />}
                <div className="flex w-full items-center gap-3">
                  <Meter signal={s.signal} candidates={list.filter((c) => c.slug === s.slug)} />
                </div>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <Card title="Candidatos" right={<span className="text-fg-subtle">aprovados e reprovados</span>}>
        {list.length === 0 ? (
          <Empty>Nenhum candidato ainda. Eles aparecem quando uma live tem um pico de energia.</Empty>
        ) : (
          <ul className="divide-y divide-line">
            {list.map((c) => (
              <li
                key={c.id}
                className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 py-2.5 md:grid-cols-[64px_120px_56px_1fr]"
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
        )}
      </Card>
      <Card title="Log" right={<span className="text-fg-subtle">o que o lance fez por último</span>}>
        {!(state.data?.logs || []).length ? (
          <Empty>Nada no log ainda.</Empty>
        ) : (
          <ul className="max-h-80 space-y-0.5 overflow-y-auto font-mono text-[12px]">
            {(state.data?.logs || []).map((l, i) => (
              <li key={i} className={l.level === "error" ? "text-danger" : l.level === "warn" ? "text-warn" : "text-fg-muted"}>
                <span className="text-fg-subtle">{l.time}</span> {l.slug && <span className="text-fg">[{l.slug}]</span>} {l.msg}
              </li>
            ))}
          </ul>
        )}
      </Card>
    </Page>
  );
}
