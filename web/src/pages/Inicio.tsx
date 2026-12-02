import { useState } from "react";
import { useLanceState, usePublish, useSetup } from "../api";
import { Page } from "../ui";

const LINKS: Record<string, string> = {
  live: "#/ao-vivo?add",
  budget: "#/custos",
  youtube: "#/publicacao",
  faces: "#/clipes",
};

function hm(ts: number) {
  const d = new Date(ts * 1000);
  const time = d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  return d.toDateString() === new Date().toDateString() ? time : `amanhã ${time}`;
}

function greeting(): string {
  const h = new Date().getHours();
  return h < 5 ? "Boa noite" : h < 12 ? "Bom dia" : h < 18 ? "Boa tarde" : "Boa noite";
}

// o que falta configurar; recolhido quando so falta opcional
function Steps() {
  const q = useSetup();
  const s = q.data;
  const missing = s ? s.steps.filter((x) => !x.done && !x.optional).length : 0;
  const [open, setOpen] = useState(false);
  if (!s) return null;
  const show = open || missing > 0;
  if (!show)
    return (
      <p className="text-body text-fg-subtle">
        Tudo pronto para cortar.{" "}
        <button onClick={() => setOpen(true)} className="underline">
          ver o checklist
        </button>
      </p>
    );
  return (
    <section className="space-y-3 rounded-2xl border border-line bg-surface p-5">
      <div className="flex flex-wrap items-center gap-3">
        <div className="min-w-0 flex-1">
          <h2 className="text-headline font-semibold">
            {s.ready ? "Tudo pronto para cortar" : `Falta${missing === 1 ? "" : "m"} ${missing} passo${missing === 1 ? "" : "s"}`}
          </h2>
          <p className="text-body text-fg-muted">
            {s.done} de {s.total} prontos · os opcionais podem ficar para depois
          </p>
        </div>
        <button onClick={() => setOpen(!show)} className="rounded-lg border border-line px-3 py-2 font-medium">
          {show ? "Esconder" : "Ver o checklist"}
        </button>
      </div>
      <div
        className="h-1.5 overflow-hidden rounded-full bg-muted"
        role="progressbar"
        aria-valuenow={s.done}
        aria-valuemax={s.total}
      >
        <div className="h-full bg-accent" style={{ width: `${(s.done / Math.max(1, s.total)) * 100}%` }} />
      </div>
      {show && (
        <ul className="grid gap-x-6 sm:grid-cols-2">
          {s.steps.map((step) => (
            <li key={step.id} className="flex gap-3 py-2">
              <span
                aria-label={step.done ? "pronto" : "falta"}
                className={`mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full text-caption font-bold ${
                  step.done ? "bg-live text-bg" : "border border-fg-subtle text-fg-subtle"
                }`}
              >
                {step.done ? "✓" : ""}
              </span>
              <div className="min-w-0">
                <div className={step.done ? "text-fg-muted" : "font-medium"}>
                  {step.label}
                  {step.optional && <span className="ml-2 text-footnote text-fg-subtle">opcional</span>}
                </div>
                {!step.done && (
                  <p className="text-footnote text-fg-subtle">
                    {step.how}
                    {LINKS[step.id] && (
                      <a href={LINKS[step.id]} className="ml-1 underline">
                        abrir
                      </a>
                    )}
                  </p>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
      {show && (
        <p className="text-footnote text-fg-subtle">
          Chaves de API ficam no arquivo .env, que o painel nunca lê de volta. Depois de mudar o .env, feche e abra o
          lance.
        </p>
      )}
    </section>
  );
}

// o que o canal faz hoje: quanto saiu e o que sai a seguir
function Canal() {
  const q = usePublish();
  const d = q.data;
  if (!d) return null;
  const next = d.auto.next_ids[0];
  const clip = d.ready.find((c) => c.id === next);
  const at = d.auto.next_at[0];
  return (
    <a href="#/publicacao" className="flex flex-col gap-2.5 rounded-2xl border border-line bg-surface p-5 hover:bg-muted">
      <span className="text-body text-fg-muted">No canal hoje</span>
      <span className="text-title2 font-bold tracking-tight">
        {d.quota.used_today}{" "}
        <span className="text-headline font-medium text-fg-subtle">
          de {d.auto.on ? d.auto.daily_max : `~${d.quota.limit}`} enviado{d.quota.used_today === 1 ? "" : "s"}
        </span>
      </span>
      <span className="line-clamp-2 text-footnote text-fg-subtle">
        {!d.account.ready
          ? "YouTube não conectado"
          : !d.auto.on
            ? "publicar sozinho desligado"
            : clip && at
              ? `${hm(at)}: ${clip.title}`
              : "nenhum aprovado na fila"}
      </span>
    </a>
  );
}

export function Inicio() {
  const state = useLanceState();
  const d = state.data;
  const lives = (d?.streams || []).filter((s) => s.status === "active");
  const onAir = lives.filter((s) => s.live);
  const pending = d?.review_pending ?? 0;
  const usd = d?.cost?.hoje?.usd ?? 0;
  const brl = usd * (d?.cost?.brl || 5.4);
  const recent = (d?.clips || []).slice(0, 5);

  const sub =
    onAir.length || pending
      ? `${onAir.length} live${onAir.length === 1 ? "" : "s"} no ar e ${pending} clipe${pending === 1 ? "" : "s"} esperando você.`
      : "Nada no ar agora.";

  return (
    <Page title={greeting()} sub={sub}>
      <section aria-label="Resumo do dia" className="grid grid-cols-2 gap-3 md:gap-4 lg:grid-cols-4">
        <a href="#/clipes" className="flex flex-col gap-2.5 rounded-2xl bg-accent p-5 text-[#141414] hover:opacity-90">
          <span className="text-body font-medium">Para revisar</span>
          <span className="text-title2 font-bold tracking-tight">
            {pending} <span className="text-headline font-medium">clipe{pending === 1 ? "" : "s"}</span>
          </span>
          <span className="font-semibold">{pending ? "Revisar agora →" : "Nada esperando"}</span>
        </a>
        <Canal />
        <a href="#/ao-vivo" className="flex flex-col gap-2.5 rounded-2xl border border-line bg-surface p-5 hover:bg-muted">
          <span className="text-body text-fg-muted">No ar agora</span>
          <span className="text-title2 font-bold tracking-tight">
            {onAir.length}{" "}
            <span className="text-headline font-medium text-fg-subtle">
              de {lives.length} live{lives.length === 1 ? "" : "s"}
            </span>
          </span>
          <span className="flex flex-wrap gap-2">
            {onAir.map((s) => (
              <span key={s.slug} className="rounded-full bg-live/10 px-2.5 py-0.5 text-footnote font-semibold text-live">
                {s.slug}
              </span>
            ))}
          </span>
        </a>
        <a href="#/custos" className="flex flex-col gap-2.5 rounded-2xl border border-line bg-surface p-5 hover:bg-muted">
          <span className="text-body text-fg-muted">Gasto hoje</span>
          <span className="text-title2 font-bold tracking-tight">
            {brl.toLocaleString("pt-BR", { style: "currency", currency: "BRL" })}
          </span>
          <span className="text-footnote text-fg-subtle">US$ {usd.toFixed(2)} · ver os gastos</span>
        </a>
      </section>

      <Steps />

      <div className="flex flex-wrap gap-2">
        <a href="#/ao-vivo?add" className="rounded-xl bg-fg px-4 py-2.5 font-semibold text-bg">
          + Acompanhar uma live
        </a>
        <a href="#/ao-vivo?vod" className="rounded-xl border border-line bg-surface px-4 py-2.5 font-semibold">
          Cortar um vídeo que já passou
        </a>
      </div>
      {recent.length > 0 && (
        <section className="space-y-3">
          <div className="flex items-baseline justify-between">
            <h2 className="text-headline font-semibold">Últimos clipes</h2>
            <a href="#/clipes" className="text-body font-semibold text-accent-text">
              Ver todos
            </a>
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            {recent.map((c) => (
              <a key={c.id} href="#/clipes" className="space-y-1.5">
                <div className="relative aspect-[9/16] overflow-hidden rounded-xl bg-muted">
                  {c.has_thumb && <img src={c.thumb_url} alt="" loading="lazy" className="h-full w-full object-cover" />}
                  <span className="absolute left-2 top-2 rounded-full bg-black/60 px-2 text-footnote font-bold text-white">
                    {c.score.toFixed(1)}
                  </span>
                </div>
                <span className="line-clamp-2 block text-body font-medium leading-snug">
                  {c.title || c.hook || `clipe #${c.id}`}
                </span>
                <span className="block text-footnote text-fg-subtle">
                  {c.slug} · {c.when}
                </span>
              </a>
            ))}
          </div>
        </section>
      )}
    </Page>
  );
}
