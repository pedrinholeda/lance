import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { postData, postJson, useLanceState } from "../api";
import type { Clip, ClipFaces, Parts } from "../api";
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

const LAYOUTS: [string, string][] = [
  ["stack", "empilhado"],
  ["pip", "janela"],
  ["face", "rosto"],
  ["game", "jogo"],
];

function secs(s: number) {
  return `${Math.max(0, s).toFixed(1).replace(".", ",")}s`;
}

function fmt(d: number) {
  if (Math.abs(d) < 0.05) return "0s";
  return `${d > 0 ? "+" : "−"}${Math.abs(d).toFixed(1).replace(".", ",")}s`;
}

// camera errada: um frame do clipe com os rostos; tocar no certo refaz e ensina o canal
function CameraPicker({ clip, onSaved }: { clip: Clip; onSaved: () => void }) {
  const [data, setData] = useState<ClipFaces | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState("");
  useEffect(() => {
    setData(null);
    setMsg("");
  }, [clip.id]);

  async function open() {
    setBusy("abrindo");
    setMsg("");
    const r = await postData<ClipFaces>(`/api/clip/${clip.id}/faces`, {});
    setBusy(null);
    if (!r.ok || !r.data) return setMsg(r.error || "não deu para abrir");
    setData(r.data);
    if (!r.data.faces.length) setMsg("nenhum rosto neste frame");
  }

  async function pick(i: number) {
    setBusy("refazendo");
    setMsg("refazendo com a câmera nova… (sem custo de API)");
    const r = await postJson(`/api/clip/${clip.id}/camera`, { face: i });
    setBusy(null);
    setMsg(r.ok ? "pronto: os próximos clipes deste canal já reconhecem esse rosto" : r.error || "falhou");
    if (r.ok) {
      setData(null);
      onSaved();
    }
  }

  if (!data) {
    return (
      <div className="flex items-center gap-3">
        <button
          onClick={open}
          disabled={busy !== null}
          className="rounded-lg border border-line px-3 py-1.5 text-[12px] disabled:opacity-50"
        >
          {busy === "abrindo" ? "procurando rostos…" : "Câmera errada? Escolher o rosto"}
        </button>
        <span className="text-[12px] text-fg-subtle">{msg}</span>
      </div>
    );
  }
  const src = `${data.image}?t=${clip.id}-${data.faces.length}-${data.width}`;
  return (
    <div className="space-y-2">
      <p className="text-[12px] text-fg-muted">Toque no rosto do streamer.</p>
      <div className="relative overflow-hidden rounded-lg">
        <img src={src} alt="frame do clipe" className="block w-full" />
        {data.faces.map((f) => (
          <button
            key={f.i}
            onClick={() => pick(f.i)}
            disabled={busy !== null}
            aria-label={`rosto ${f.i + 1}${f.current ? ", câmera atual" : ""}`}
            className={`absolute rounded-md border-2 ${f.current ? "border-accent" : "border-white"} bg-black/10 hover:bg-accent/30`}
            style={{
              left: `${f.x * 100}%`,
              top: `${f.y * 100}%`,
              width: `${f.w * 100}%`,
              height: `${f.h * 100}%`,
            }}
          >
            <span className="absolute -top-5 left-0 rounded bg-black/70 px-1 text-[10px] text-white">
              {f.i + 1}
              {f.match != null && f.match >= 0.4 ? " · streamer" : ""}
            </span>
          </button>
        ))}
      </div>
      <div className="flex flex-wrap gap-2">
        {data.faces.map((f) => {
          // recorte do rosto (2x o tamanho dele) direto do frame, como miniatura
          const T = 72;
          const side = Math.max(f.w * data.width, f.h * data.height) * 2;
          const x0 = (f.x + f.w / 2) * data.width - side / 2;
          const y0 = (f.y + f.h / 2) * data.height - side / 2;
          const k = T / side;
          return (
            <button
              key={f.i}
              onClick={() => pick(f.i)}
              disabled={busy !== null}
              className={`relative overflow-hidden rounded-lg border-2 ${f.current ? "border-accent" : "border-line"} disabled:opacity-50`}
              style={{
                width: T,
                height: T,
                backgroundImage: `url("${src}")`,
                backgroundSize: `${data.width * k}px ${data.height * k}px`,
                backgroundPosition: `${-x0 * k}px ${-y0 * k}px`,
              }}
              aria-label={`escolher o rosto ${f.i + 1}`}
            >
              <span className="absolute bottom-0 left-0 rounded-tr bg-black/70 px-1 text-[10px] text-white">
                {f.i + 1}
              </span>
            </button>
          );
        })}
      </div>
      <div className="flex items-center gap-3">
        <button onClick={() => setData(null)} className="text-[12px] text-fg-muted underline">
          cancelar
        </button>
        <span className="text-[12px] text-fg-subtle">
          {msg || (data.refs ? `${data.refs} foto(s) de referência deste canal` : "amarelo = câmera atual")}
        </span>
      </div>
    </div>
  );
}

// titulo, legenda e hashtags do que vai para o YouTube: muda o texto, nao o video
function PostEditor({ clip, onSaved }: { clip: Clip; onSaved: () => void }) {
  const [title, setTitle] = useState(clip.title || "");
  const [caption, setCaption] = useState(clip.caption || "");
  const [tags, setTags] = useState(clip.hashtags || "");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  useEffect(() => {
    setTitle(clip.title || "");
    setCaption(clip.caption || "");
    setTags(clip.hashtags || "");
    setMsg("");
  }, [clip.id, clip.title, clip.caption, clip.hashtags]);

  const changed = title !== (clip.title || "") || caption !== (clip.caption || "") || tags !== (clip.hashtags || "");

  async function save() {
    setBusy(true);
    const r = await postJson(`/api/clip/${clip.id}/post`, { title, caption, hashtags: tags });
    setBusy(false);
    setMsg(r.ok ? "salvo" : r.error || "falhou");
    if (r.ok) onSaved();
  }

  const field = "mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2";
  return (
    <div className="space-y-3">
      <label className="block">
        <span className="flex justify-between text-[12px] text-fg-muted">
          Título <span className="text-fg-subtle">{title.length}/100</span>
        </span>
        <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={100} className={field} />
      </label>
      <label className="block">
        <span className="text-[12px] text-fg-muted">Legenda</span>
        <textarea
          value={caption}
          onChange={(e) => setCaption(e.target.value)}
          maxLength={2000}
          rows={3}
          className={`${field} resize-y`}
        />
      </label>
      <label className="block">
        <span className="text-[12px] text-fg-muted">Hashtags</span>
        <input
          value={tags}
          onChange={(e) => setTags(e.target.value)}
          placeholder="#gta6 #cortes"
          className={`${field} text-info`}
        />
      </label>
      {(changed || msg) && (
        <div className="flex items-center gap-3">
          {changed && (
            <button
              onClick={save}
              disabled={busy || !title.trim()}
              className="rounded-lg border border-line px-3 py-1.5 font-semibold disabled:opacity-50"
            >
              salvar texto
            </button>
          )}
          <span className="text-[12px] text-fg-subtle">{msg}</span>
        </div>
      )}
    </div>
  );
}

function Editor({ clip, onSaved }: { clip: Clip; onSaved: () => void }) {
  const [hook, setHook] = useState(clip.hook || "");
  const [cta, setCta] = useState(clip.cta || "");
  const [dStart, setDStart] = useState(0);
  const [dEnd, setDEnd] = useState(0);
  const [layout, setLayout] = useState(clip.edit_layout || clip.layout);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  useEffect(() => {
    setHook(clip.hook || "");
    setCta(clip.cta || "");
    setDStart(0);
    setDEnd(0);
    setLayout(clip.edit_layout || clip.layout);
    setMsg("");
  }, [clip.id, clip.hook, clip.cta, clip.edit_layout, clip.layout]);

  const cut = clip.cut;
  const changed =
    hook !== (clip.hook || "") ||
    cta !== (clip.cta || "") ||
    dStart !== 0 ||
    dEnd !== 0 ||
    layout !== (clip.edit_layout || clip.layout);

  // passo de 0,5s, sem sair da margem guardada na fonte e com clipe de pelo menos 5s
  function moveStart(step: number) {
    if (!cut) return;
    const next = cut.start_delta + dStart + step;
    const length = cut.length - (dStart + step) + dEnd;
    if (length < 5) return setMsg("o clipe precisa de pelo menos 5s");
    if (next < cut.min_start_delta - 0.01)
      return setMsg(`chegou no limite: a fonte guardou só ${secs(-cut.min_start_delta)} antes do início`);
    setMsg("");
    setDStart(dStart + step);
  }
  function moveEnd(step: number) {
    if (!cut) return;
    const next = cut.end_delta + dEnd + step;
    const length = cut.length - dStart + dEnd + step;
    if (length < 5) return setMsg("o clipe precisa de pelo menos 5s");
    if (next > cut.max_end_delta + 0.01)
      return setMsg(`chegou no limite: a fonte guardou só ${secs(cut.max_end_delta)} depois do fim`);
    setMsg("");
    setDEnd(dEnd + step);
  }

  async function save() {
    setBusy(true);
    setMsg("refazendo o vídeo… (sem custo de API)");
    const body: Record<string, unknown> = { hook, show_hook: !!hook.trim(), cta, show_cta: !!cta.trim() };
    if (dStart) body.cut_start = dStart;
    if (dEnd) body.cut_end = dEnd;
    if (layout !== (clip.edit_layout || clip.layout)) body.layout = layout;
    const r = await postJson(`/api/clip/${clip.id}/edit`, body);
    setBusy(false);
    setMsg(r.ok ? "pronto" : r.error || "falhou");
    if (r.ok) {
      setDStart(0);
      setDEnd(0);
      onSaved();
    }
  }

  if (!clip.editable) {
    return <p className="text-[12px] text-fg-subtle">Clipe de antes da edição: não dá para refazer.</p>;
  }
  const extended = cut ? cut.start_delta + dStart < 0 || cut.end_delta + dEnd > 0 : false;
  return (
    <div className="space-y-3">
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

      {clip.has_face && (
        <div>
          <span className="text-[12px] text-fg-muted">Layout</span>
          <div className="mt-1 grid grid-cols-4 gap-1 rounded-lg bg-muted p-1">
            {LAYOUTS.map(([v, l]) => (
              <button
                key={v}
                onClick={() => setLayout(v)}
                className={`rounded-md py-1.5 text-[12px] ${layout === v ? "bg-surface font-semibold" : "text-fg-muted"}`}
              >
                {l}
              </button>
            ))}
          </div>
        </div>
      )}

      <CameraPicker clip={clip} onSaved={onSaved} />

      {cut && (
        <div>
          <span className="flex justify-between text-[12px] text-fg-muted">
            Corte
            <span className="text-fg-subtle">
              início {fmt(cut.start_delta + dStart)} · fim {fmt(cut.end_delta + dEnd)} ·{" "}
              {(cut.length - dStart + dEnd).toFixed(1).replace(".", ",")}s
            </span>
          </span>
          <div className="mt-1 grid grid-cols-4 gap-1">
            {(
              [
                ["início −0,5s", () => moveStart(-0.5)],
                ["início +0,5s", () => moveStart(0.5)],
                ["fim −0,5s", () => moveEnd(-0.5)],
                ["fim +0,5s", () => moveEnd(0.5)],
              ] as [string, () => void][]
            ).map(([l, fn]) => (
              <button key={l} onClick={fn} className="rounded-lg border border-line py-1.5 text-[12px]">
                {l}
              </button>
            ))}
          </div>
          <p className="mt-1 text-[11px] text-fg-subtle">
            Dá para estender mais {secs(-cut.min_start_delta + cut.start_delta + dStart)} antes e{" "}
            {secs(cut.max_end_delta - cut.end_delta - dEnd)} depois.
          </p>
          {extended && (
            <p className="mt-1 text-[11px] text-warn">O trecho estendido não tem legenda (não foi transcrito).</p>
          )}
        </div>
      )}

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

type Rebrand = { running: boolean; done: number; total: number; failed: number };

// clipes que sairam antes da marca nova: refaz todos os pendentes com a marca de agora
function RebrandPending({ pending }: { pending: number }) {
  const qc = useQueryClient();
  const [st, setSt] = useState<Rebrand | null>(null);
  const [err, setErr] = useState("");

  useEffect(() => {
    let alive = true;
    async function poll() {
      try {
        const r = await fetch("/api/rebrand");
        const j = (await r.json()) as Rebrand;
        if (!alive) return;
        setSt(j);
        if (j.running) window.setTimeout(poll, 3000);
        else qc.invalidateQueries({ queryKey: ["state"] });
      } catch {
        /* painel fora: tenta de novo quando a pessoa clicar */
      }
    }
    poll();
    return () => {
      alive = false;
    };
  }, [qc, st?.running]);

  async function start() {
    if (!window.confirm(`Refazer os ${pending} clipes pendentes com a marca de agora? Não gasta API; leva um tempo.`))
      return;
    setErr("");
    const r = await postJson("/api/rebrand", {});
    if (!r.ok) return setErr(r.error || "não deu para começar");
    setSt({ running: true, done: 0, total: pending, failed: 0 });
  }

  if (st?.running)
    return (
      <span className="text-[12px] text-fg-muted">
        refazendo com a marca nova: {st.done} de {st.total}
        {st.failed ? ` · ${st.failed} falharam` : ""}
      </span>
    );
  if (!pending) return null;
  return (
    <span className="flex items-center gap-2">
      <button onClick={start} className="rounded-lg border border-line px-3 py-1.5 text-[12px] hover:bg-muted">
        Refazer pendentes com a marca nova
      </button>
      {st && st.total > 0 && !st.running && (
        <span className="text-[12px] text-fg-subtle">
          último lote: {st.done - st.failed} de {st.total} refeitos
        </span>
      )}
      {err && <span className="text-[12px] text-danger">{err}</span>}
    </span>
  );
}

export function Revisao() {
  const state = useLanceState();
  const qc = useQueryClient();
  const queue = useMemo(
    () => (state.data?.review_queue || state.data?.clips || []).filter((c) => c.review === "pending" && c.video_url),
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
      <RebrandPending pending={queue.length} />
      <div className="hidden flex-wrap items-center gap-x-4 gap-y-1 text-[12px] text-fg-subtle md:flex">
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
        // no celular: so o video, o resto rolando embaixo e a decisao presa no rodape
        <div className="grid gap-4 pb-24 lg:grid-cols-[260px_minmax(0,360px)_1fr] lg:pb-0">
          <aside className="hidden space-y-1 lg:block lg:max-h-[78vh] lg:overflow-y-auto">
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
              className="mx-auto aspect-[9/16] max-h-[68vh] w-full rounded-xl bg-black object-contain lg:max-h-none"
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
              <h3 className="text-[12px] font-semibold text-fg-subtle">Ajustes</h3>
              <Editor clip={sel} onSaved={() => qc.invalidateQueries({ queryKey: ["state"] })} />
            </section>
            <section className="space-y-2 rounded-xl border border-line bg-surface p-4">
              <h3 className="text-[12px] font-semibold text-fg-subtle">Post no YouTube</h3>
              <PostEditor clip={sel} onSaved={() => qc.invalidateQueries({ queryKey: ["state"] })} />
            </section>
            <p className="text-[12px] text-fg-subtle">
              Aprovar ou rejeitar conta como voto e ensina a nota mínima (lance.py calibrar). Nenhum dos dois gasta
              API.
            </p>
            <div className="fixed inset-x-0 bottom-0 z-10 flex gap-2 border-t border-line bg-bg p-3 lg:static lg:border-0 lg:bg-transparent lg:p-0">
              <a
                href={sel.video_url || undefined}
                download={`${sel.slug || "clipe"}-${sel.id}.mp4`}
                title="Baixar o vídeo (para postar à mão)"
                className="flex items-center rounded-lg border border-line px-4 py-3 font-semibold"
              >
                Baixar
              </a>
              <button
                onClick={() => decide("rejected")}
                className="flex-1 rounded-lg border border-line px-4 py-3 font-semibold text-danger"
              >
                Rejeitar{" "}
                <span className="hidden md:inline">
                  <Kbd>R</Kbd>
                </span>
              </button>
              <button
                onClick={() => decide("approved")}
                className="flex-1 rounded-lg bg-accent px-4 py-3 font-semibold text-[#141414]"
              >
                Aprovar{" "}
                <span className="hidden md:inline">
                  <Kbd>A</Kbd>
                </span>
              </button>
            </div>
          </div>
        </div>
      )}
    </Page>
  );
}
