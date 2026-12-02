import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useState } from "react";
import { postData, useClips, useLanceState } from "../api";
import type { ClipTab, Restyle } from "../api";
import { ClipView } from "../ClipView";
import { Compilado } from "../Compilado";
import { Card, Empty, Page, TaskBar } from "../ui";

const TABS: [ClipTab, string][] = [
  ["revisar", "Para revisar"],
  ["aprovados", "Aprovados"],
  ["publicados", "Publicados"],
  ["rejeitados", "Rejeitados"],
];

type Bulk = { ok: boolean; done?: number; errors?: string[]; url?: string; error?: string };

// "#/clipes?clip=12&aba=aprovados": abre um clipe vindo de outra tela (o Editar do Canal).
// Le uma vez e limpa o endereco; fechar o clipe volta para a tela de onde veio.
function linkedClip(): { tab: ClipTab; id: number } | null {
  const q = new URLSearchParams(window.location.hash.split("?")[1] || "");
  const id = Number(q.get("clip"));
  if (!id) return null;
  const aba = q.get("aba");
  const tab = TABS.some(([t]) => t === aba) ? (aba as ClipTab) : "aprovados";
  window.history.replaceState(null, "", "#/clipes");
  return { tab, id };
}

// refazer em lote: o progresso do servidor enquanto roda
function useRestyle(): [Restyle | null, () => void] {
  const [st, setSt] = useState<Restyle | null>(null);
  const [tick, setTick] = useState(0);
  const qc = useQueryClient();
  useEffect(() => {
    let alive = true;
    let timer = 0;
    async function poll() {
      try {
        const j = (await (await fetch("/api/rebrand")).json()) as Restyle;
        if (!alive) return;
        setSt(j);
        if (j.running) timer = window.setTimeout(poll, 2500);
        else qc.invalidateQueries({ queryKey: ["clips"] });
      } catch {
        /* painel fora: tenta de novo na proxima acao */
      }
    }
    poll();
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [tick, qc]);
  return [st, () => setTick((t) => t + 1)];
}

export function Clipes() {
  const qc = useQueryClient();
  const state = useLanceState();
  const [linked] = useState(linkedClip);
  const [tab, setTab] = useState<ClipTab>(linked?.tab ?? "revisar");
  const [slug, setSlug] = useState("");
  const [order, setOrder] = useState("novos");
  const [fav, setFav] = useState(false);
  const [sel, setSel] = useState<Set<number>>(new Set());
  const [openId, setOpenId] = useState<number | null>(linked?.id ?? null);
  const [menu, setMenu] = useState(false);
  const [busy, setBusy] = useState(false);
  const [busyAction, setBusyAction] = useState("");
  const [note, setNote] = useState<{ ok: boolean; text: string; url?: string } | null>(null);
  const [restyle, pollRestyle] = useRestyle();
  const q = useClips(tab, slug, order, fav);
  const clips = useMemo(() => q.data?.clips || [], [q.data]);
  const counts = q.data?.counts;
  const lives = (state.data?.streams || []).map((s) => s.slug);
  const templates = state.data?.options?.templates || ["default"];
  const fb = state.data?.feedback;

  // trocar de aba, live ou ordem desmarca tudo (o que estava marcado sumiu da lista)
  useEffect(() => setSel(new Set()), [tab, slug, order, fav]);

  const openIdx = clips.findIndex((c) => c.id === openId);
  if (openId !== null && openIdx >= 0) {
    const clip = clips[openIdx];
    return (
      <ClipView
        clip={clip}
        position={`${openIdx + 1} de ${counts?.[tab] ?? clips.length} · ${TABS.find((t) => t[0] === tab)?.[1].toLowerCase()}`}
        onClose={() => (linked && clip.id === linked.id ? window.history.back() : setOpenId(null))}
        onPrev={openIdx > 0 ? () => setOpenId(clips[openIdx - 1].id) : undefined}
        onNext={openIdx < clips.length - 1 ? () => setOpenId(clips[openIdx + 1].id) : undefined}
        onDecided={() => {
          // decidido sai da aba "para revisar": vai para o proximo
          const next = clips[openIdx + 1] || clips[openIdx - 1];
          setOpenId(tab === "revisar" ? (next?.id ?? null) : clip.id);
        }}
      />
    );
  }

  function toggle(id: number) {
    const next = new Set(sel);
    if (next.has(id)) next.delete(id);
    else next.add(id);
    setSel(next);
  }

  async function bulk(action: string, extra: Record<string, unknown> = {}) {
    const ids = [...sel];
    if (!ids.length) return;
    if (
      action === "delete" &&
      !window.confirm(`Apagar ${ids.length} clipe(s) e os arquivos deles? Não dá para desfazer.`)
    )
      return;
    setBusy(true);
    setBusyAction(action);
    setMenu(false);
    setNote(null);
    const r = await postData<Bulk>("/api/clips/bulk", { ids, action, ...extra });
    setBusy(false);
    if (!r.ok) return setNote({ ok: false, text: r.error || "não deu certo" });
    const n = ids.length;
    if (action === "style") {
      pollRestyle();
      setNote({ ok: true, text: `refazendo ${n} clipe(s) com o estilo, em segundo plano` });
    } else if (action === "compile") {
      setNote({ ok: true, text: "compilado pronto", url: r.data?.url });
    } else {
      const labels: Record<string, string> = {
        approve: "aprovados",
        reject: "rejeitados",
        pending: "de volta para revisar",
        delete: "apagados",
        favorite: "nos favoritos",
        unfavorite: "fora dos favoritos",
      };
      const errs = r.data?.errors?.length ? ` · ${r.data.errors.length} não: ${r.data.errors[0]}` : "";
      setNote({ ok: true, text: `${r.data?.done ?? n} ${labels[action]}${errs}` });
      setSel(new Set());
    }
    qc.invalidateQueries({ queryKey: ["clips"] });
    qc.invalidateQueries({ queryKey: ["state"] });
  }

  function downloadAll() {
    // um download por clipe marcado (o navegador pode pedir para permitir varios)
    clips
      .filter((c) => sel.has(c.id) && c.video_url)
      .forEach((c, i) =>
        window.setTimeout(() => {
          const a = document.createElement("a");
          a.href = c.video_url!;
          a.download = `${c.slug || "clipe"}-${c.id}.mp4`;
          a.click();
        }, i * 400),
      );
  }

  const allOn = clips.length > 0 && clips.every((c) => sel.has(c.id));
  const sub = fb?.rated
    ? `Toque num clipe para revisar; marque vários para agir de uma vez. Acerto do juiz: ${Math.round((fb.precision || 0) * 100)}%.`
    : "Toque num clipe para revisar; marque vários para agir de uma vez.";
  const field = "rounded-lg border border-line bg-surface px-3 py-2";

  return (
    <Page title="Clipes" sub={sub}>
      <div className="flex flex-wrap items-center gap-3">
        <div role="tablist" aria-label="Situação" className="flex flex-wrap gap-1 rounded-xl bg-muted p-1">
          {TABS.map(([id, label]) => (
            <button
              key={id}
              role="tab"
              aria-selected={tab === id}
              onClick={() => setTab(id)}
              className={`rounded-lg px-3.5 py-2 ${tab === id ? "bg-surface font-semibold" : "text-fg-muted"}`}
            >
              {label} <span className="text-fg-subtle">{counts?.[id] ?? ""}</span>
            </button>
          ))}
        </div>
        <span className="flex-1" />
        <button
          onClick={() => setFav(!fav)}
          aria-pressed={fav}
          className={`${field} font-medium ${fav ? "border-accent text-accent-text" : ""}`}
        >
          {fav ? "★ Só favoritos" : "☆ Só favoritos"}
        </button>
        <label className="flex items-center gap-2 text-body text-fg-muted">
          Live
          <select value={slug} onChange={(e) => setSlug(e.target.value)} className={field}>
            <option value="">todas</option>
            {lives.map((s) => (
              <option key={s}>{s}</option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2 text-body text-fg-muted">
          Ordem
          <select value={order} onChange={(e) => setOrder(e.target.value)} className={field}>
            <option value="novos">mais novos</option>
            <option value="nota">maior nota</option>
          </select>
        </label>
        <button
          onClick={() => setSel(allOn ? new Set() : new Set(clips.map((c) => c.id)))}
          disabled={!clips.length}
          className={`${field} font-medium disabled:opacity-50`}
        >
          {allOn ? "Desmarcar todos" : `Marcar todos (${clips.length})`}
        </button>
      </div>

      {restyle?.running && (
        <div className="space-y-2 rounded-xl bg-muted px-4 py-3">
          <p role="status" className="text-body">
            Refazendo com o estilo: {restyle.done} de {restyle.total}
            {restyle.failed ? ` · ${restyle.failed} falharam` : ""}
          </p>
          <div
            className="h-2 overflow-hidden rounded-full bg-surface"
            role="progressbar"
            aria-valuenow={restyle.done}
            aria-valuemax={restyle.total}
          >
            <div
              className="h-full rounded-full bg-accent transition-[width] duration-500"
              style={{ width: `${(restyle.done / Math.max(1, restyle.total)) * 100}%` }}
            />
          </div>
          {restyle.current && (
            <TaskBar taskKey={`clip:${restyle.current}`} active label={`clipe #${restyle.current}`} />
          )}
        </div>
      )}
      {busy && busyAction === "compile" && <TaskBar taskKey="compilado" active label="montando o compilado" />}
      {note && (
        <p
          role={note.ok ? "status" : "alert"}
          className={`rounded-xl px-4 py-2.5 text-body ${note.ok ? "bg-muted" : "border border-danger text-danger"}`}
        >
          {note.text}
          {note.url && (
            <a href={note.url} target="_blank" rel="noreferrer" className="ml-2 font-semibold underline">
              abrir o vídeo
            </a>
          )}
        </p>
      )}

      {q.isLoading ? (
        <Empty>Carregando…</Empty>
      ) : clips.length === 0 ? (
        <Empty>
          {fav
            ? "Nenhum favorito aqui. Toque na estrela de um clipe para favoritar."
            : tab === "revisar"
              ? "Nada esperando revisão. Quando um clipe sair, ele aparece aqui."
              : "Nenhum clipe aqui."}
        </Empty>
      ) : (
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-5">
          {clips.map((c) => {
            const on = sel.has(c.id);
            return (
              <article key={c.id} className="relative space-y-1.5">
                <button
                  onClick={() => setOpenId(c.id)}
                  aria-label={`Abrir: ${c.title || c.hook || `clipe #${c.id}`}`}
                  className={`block aspect-[9/16] w-full overflow-hidden rounded-2xl bg-muted ${
                    on ? "outline outline-[3px] outline-offset-2 outline-accent" : ""
                  }`}
                >
                  {c.has_thumb && <img src={c.thumb_url} alt="" loading="lazy" className="h-full w-full object-cover" />}
                </button>
                <button
                  onClick={() => toggle(c.id)}
                  aria-pressed={on}
                  aria-label={`${on ? "Desmarcar" : "Marcar"} clipe #${c.id}`}
                  className={`absolute left-2.5 top-2.5 flex size-7 items-center justify-center rounded-lg border-2 text-body font-bold ${
                    on ? "border-accent bg-accent text-[#141414]" : "border-black/30 bg-white/85 text-transparent"
                  }`}
                >
                  ✓
                </button>
                <button
                  onClick={async () => {
                    await postData("/api/clips/bulk", { ids: [c.id], action: c.favorite ? "unfavorite" : "favorite" });
                    qc.invalidateQueries({ queryKey: ["clips"] });
                  }}
                  aria-pressed={!!c.favorite}
                  aria-label={c.favorite ? `Tirar #${c.id} dos favoritos` : `Favoritar #${c.id}`}
                  title={c.favorite ? "Tirar dos favoritos" : "Favoritar"}
                  className={`absolute right-2.5 top-10 flex size-8 items-center justify-center rounded-full text-headline leading-none ${
                    c.favorite ? "bg-accent text-[#141414]" : "bg-black/45 text-white"
                  }`}
                >
                  {c.favorite ? "★" : "☆"}
                </button>
                <span
                  className={`absolute right-2.5 top-2.5 rounded-full px-2 text-footnote font-bold ${
                    c.score >= 7.5 ? "bg-accent text-[#141414]" : "bg-black/60 text-white"
                  }`}
                >
                  {c.score.toFixed(1)}
                </span>
                <span className="line-clamp-2 block text-body font-medium leading-snug">
                  {c.title || c.hook || `clipe #${c.id}`}
                </span>
                <span className="block text-footnote text-fg-subtle">
                  {c.slug} · {c.when}
                  {c.duration ? ` · ${Math.round(c.duration)}s` : ""}
                </span>
              </article>
            );
          })}
        </div>
      )}

      {sel.size > 0 && (
        <div
          role="toolbar"
          aria-label="Ações nos clipes marcados"
          className="sticky bottom-4 z-10 flex flex-wrap items-center gap-2 rounded-2xl bg-fg p-3 text-bg shadow-xl"
        >
          <strong className="px-2">
            {sel.size} marcado{sel.size === 1 ? "" : "s"}
          </strong>
          {tab !== "aprovados" && tab !== "publicados" && (
            <button
              onClick={() => bulk("approve")}
              disabled={busy}
              className="rounded-lg bg-accent px-3.5 py-2 font-semibold text-[#141414]"
            >
              Aprovar
            </button>
          )}
          {tab !== "rejeitados" && (
            <button onClick={() => bulk("reject")} disabled={busy} className="rounded-lg border border-bg/30 px-3.5 py-2">
              Rejeitar
            </button>
          )}
          {tab !== "revisar" && tab !== "publicados" && (
            <button onClick={() => bulk("pending")} disabled={busy} className="rounded-lg border border-bg/30 px-3.5 py-2">
              Voltar para revisar
            </button>
          )}
          <button onClick={() => bulk("favorite")} disabled={busy} className="rounded-lg border border-bg/30 px-3.5 py-2">
            ★ Favoritar
          </button>
          {fav && (
            <button onClick={() => bulk("unfavorite")} disabled={busy} className="rounded-lg border border-bg/30 px-3.5 py-2">
              Tirar dos favoritos
            </button>
          )}
          <div className="relative">
            <button
              onClick={() => setMenu(!menu)}
              aria-expanded={menu}
              disabled={busy || restyle?.running}
              className="rounded-lg border border-bg/30 px-3.5 py-2 disabled:opacity-50"
            >
              Aplicar estilo ▾
            </button>
            {menu && (
              <div
                role="menu"
                className="absolute bottom-12 left-0 w-72 space-y-0.5 rounded-xl border border-line bg-surface p-2 text-fg shadow-xl"
              >
                <p className="px-2.5 py-1.5 text-footnote text-fg-subtle">
                  Refaz o visual sem gastar API; corte e gancho ficam.
                </p>
                <button
                  role="menuitem"
                  onClick={() => bulk("style")}
                  className="block w-full rounded-lg px-2.5 py-2 text-left font-semibold hover:bg-muted"
                >
                  O estilo de cada live (o de agora)
                </button>
                {templates.map((t) => (
                  <button
                    key={t}
                    role="menuitem"
                    onClick={() => bulk("style", { template: t })}
                    className="block w-full rounded-lg px-2.5 py-2 text-left hover:bg-muted"
                  >
                    {t}
                  </button>
                ))}
                <a href="#/montagem" role="menuitem" className="block rounded-lg px-2.5 py-2 font-semibold text-accent-text">
                  Editar estilos →
                </a>
              </div>
            )}
          </div>
          <button
            onClick={() => bulk("compile")}
            disabled={busy || sel.size < 2}
            title={sel.size < 2 ? "marque pelo menos 2" : "junta num vídeo só, na ordem em que aconteceram"}
            className="rounded-lg border border-bg/30 px-3.5 py-2 disabled:opacity-50"
          >
            Juntar em compilado
          </button>
          <button onClick={downloadAll} className="rounded-lg border border-bg/30 px-3.5 py-2">
            Baixar
          </button>
          <span className="flex-1" />
          <button onClick={() => bulk("delete")} disabled={busy} className="rounded-lg px-3 py-2 font-semibold text-danger-inverse">
            Apagar
          </button>
          <button onClick={() => setSel(new Set())} aria-label="Desmarcar todos" className="rounded-lg px-3 py-2">
            ✕
          </button>
        </div>
      )}

      <Card title="Compilado do dia">
        <Compilado slugs={lives} />
      </Card>
    </Page>
  );
}
