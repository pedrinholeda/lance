import { useState } from "react";
import { AddLive } from "../AddLive";
import { useLanceState, useSetup } from "../api";
import { ImportVod } from "../ImportVod";
import { Card, Page } from "../ui";

const LINKS: Record<string, string> = {
  budget: "#/configuracoes",
  youtube: "#/publicacao",
  faces: "#/revisao",
};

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
  return (
    <section className="space-y-3 rounded-2xl border border-line bg-surface p-5">
      <div className="flex flex-wrap items-center gap-3">
        <div className="min-w-0 flex-1">
          <h2 className="text-[16px] font-semibold">
            {s.ready ? "Tudo pronto para cortar" : `Falta${missing === 1 ? "" : "m"} ${missing} passo${missing === 1 ? "" : "s"}`}
          </h2>
          <p className="text-[13px] text-fg-muted">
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
                className={`mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${
                  step.done ? "bg-live text-bg" : "border border-fg-subtle text-fg-subtle"
                }`}
              >
                {step.done ? "✓" : ""}
              </span>
              <div className="min-w-0">
                <div className={step.done ? "text-fg-muted" : "font-medium"}>
                  {step.label}
                  {step.optional && <span className="ml-2 text-[12px] text-fg-subtle">opcional</span>}
                </div>
                {!step.done && (
                  <p className="text-[12px] text-fg-subtle">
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
        <p className="text-[12px] text-fg-subtle">
          Chaves de API ficam no arquivo .env, que o painel nunca lê de volta. Depois de mudar o .env, feche e abra o
          lance.
        </p>
      )}
    </section>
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
      <section aria-label="Resumo do dia" className="grid gap-4 sm:grid-cols-3">
        <a href="#/ao-vivo" className="flex flex-col gap-2.5 rounded-2xl border border-line bg-surface p-5 hover:bg-muted">
          <span className="text-[13px] text-fg-muted">No ar agora</span>
          <span className="text-[32px] font-bold tracking-tight">
            {onAir.length}{" "}
            <span className="text-[16px] font-medium text-fg-subtle">
              de {lives.length} live{lives.length === 1 ? "" : "s"}
            </span>
          </span>
          <span className="flex flex-wrap gap-2">
            {onAir.map((s) => (
              <span key={s.slug} className="rounded-full bg-live/10 px-2.5 py-0.5 text-[12px] font-semibold text-live">
                {s.slug}
              </span>
            ))}
          </span>
        </a>
        <a href="#/revisao" className="flex flex-col gap-2.5 rounded-2xl bg-accent p-5 text-[#141414] hover:opacity-90">
          <span className="text-[13px] font-medium">Para revisar</span>
          <span className="text-[32px] font-bold tracking-tight">
            {pending} <span className="text-[16px] font-medium">clipe{pending === 1 ? "" : "s"}</span>
          </span>
          <span className="font-semibold">{pending ? "Revisar agora →" : "Nada esperando"}</span>
        </a>
        <a href="#/custos" className="flex flex-col gap-2.5 rounded-2xl border border-line bg-surface p-5 hover:bg-muted">
          <span className="text-[13px] text-fg-muted">Gasto hoje</span>
          <span className="text-[32px] font-bold tracking-tight">
            {brl.toLocaleString("pt-BR", { style: "currency", currency: "BRL" })}
          </span>
          <span className="text-[12px] text-fg-subtle">US$ {usd.toFixed(2)} · ver os gastos</span>
        </a>
      </section>

      <Steps />

      <section className="grid gap-4 lg:grid-cols-2">
        <Card title="Acompanhar uma live">
          <p className="mb-3 text-[13px] text-fg-muted">O lance assiste e corta sozinho enquanto ela estiver no ar.</p>
          <AddLive />
        </Card>
        <Card title="Cortar um vídeo que já passou">
          <ImportVod />
        </Card>
      </section>

      {recent.length > 0 && (
        <section className="space-y-3">
          <div className="flex items-baseline justify-between">
            <h2 className="text-[16px] font-semibold">Últimos clipes</h2>
            <a href="#/clipes" className="text-[13px] font-semibold text-accent-text">
              Ver todos
            </a>
          </div>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
            {recent.map((c) => (
              <a key={c.id} href="#/revisao" className="space-y-1.5">
                <div className="relative aspect-[9/16] overflow-hidden rounded-xl bg-muted">
                  {c.has_thumb && <img src={c.thumb_url} alt="" loading="lazy" className="h-full w-full object-cover" />}
                  <span className="absolute left-2 top-2 rounded-full bg-black/60 px-2 text-[12px] font-bold text-white">
                    {c.score.toFixed(1)}
                  </span>
                </div>
                <span className="line-clamp-2 block text-[13px] font-medium leading-snug">
                  {c.title || c.hook || `clipe #${c.id}`}
                </span>
                <span className="block text-[12px] text-fg-subtle">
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
