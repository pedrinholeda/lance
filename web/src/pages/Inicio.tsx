import { useState } from "react";
import { useLanceState, usePublish, useSetup } from "../api";
import type { Clip, Publish } from "../api";
import { Page } from "../ui";

const LINKS: Record<string, string> = {
  live: "#/ao-vivo?add",
  budget: "#/custos",
  youtube: "#/publicacao",
  faces: "#/clipes",
};

// revisar um clipe leva uns 10 s (ver, decidir, seguir)
const SECONDS_PER_CLIP = 10;
// fila maior que isso: os clipes chegam velhos ao canal
const QUEUE_WARN_DAYS = 7;

function hm(ts: number) {
  const d = new Date(ts * 1000);
  const time = d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  return d.toDateString() === new Date().toDateString() ? time : `amanhã ${time}`;
}

function greeting(): string {
  const h = new Date().getHours();
  return h < 5 ? "Boa noite" : h < 12 ? "Bom dia" : h < 18 ? "Boa tarde" : "Boa noite";
}

function today(): string {
  const s = new Date().toLocaleDateString("pt-BR", { weekday: "long", day: "numeric", month: "long" });
  return s.charAt(0).toUpperCase() + s.slice(1);
}

function plural(n: number, one: string, many: string) {
  return `${n} ${n === 1 ? one : many}`;
}

function reviewTime(n: number): string {
  const min = Math.round((n * SECONDS_PER_CLIP) / 60);
  return min < 2 ? "Menos de 2 minutos." : `Uns ${min} minutos.`;
}

// "23:33:27" vira "23:33"; o resto fica como veio
function short(when: string) {
  return /^\d\d:\d\d:\d\d$/.test(when) ? when.slice(0, 5) : when;
}

const pill = "inline-flex h-11 items-center gap-2 rounded-full px-5 font-semibold";

// o que precisa de voce agora: os clipes esperando revisao
function Review({ pending, clips }: { pending: number; clips: Clip[] }) {
  const waiting = clips.filter((c) => c.review === "pending" && c.has_thumb).slice(0, 3);
  return (
    <section
      aria-label="Para revisar"
      className="flex flex-wrap items-center gap-8 rounded-[22px] bg-surface p-6 md:p-8"
    >
      <div className="flex min-w-0 flex-[1_1_320px] flex-col gap-1.5">
        <span className="text-fg-muted">Para revisar</span>
        <span className="text-display font-bold leading-none tracking-tight">
          {pending} <span className="text-title3 font-semibold tracking-normal">{pending === 1 ? "clipe" : "clipes"}</span>
        </span>
        <span className="text-fg-muted">
          {pending ? `${reviewTime(pending)} Os mais novos aparecem primeiro.` : "Nada esperando. Os novos aparecem aqui."}
        </span>
        <div className="mt-4 flex flex-wrap gap-3">
          {pending > 0 && (
            <a href="#/clipes" className={`${pill} bg-accent text-[#141414] hover:opacity-90`}>
              Começar revisão
              <svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M3 8h10M9 4l4 4-4 4" />
              </svg>
            </a>
          )}
          <a href="#/clipes" className={`${pill} bg-muted font-medium hover:bg-line`}>
            Ver todos os clipes
          </a>
        </div>
      </div>
      {waiting.length > 0 && (
        <div aria-hidden="true" className="hidden gap-2.5 sm:flex">
          {waiting.map((c, i) => (
            <img
              key={c.id}
              src={c.thumb_url}
              alt=""
              className="aspect-[9/16] w-24 rounded-[14px] bg-muted object-cover"
              style={{ opacity: 1 - i * 0.25 }}
            />
          ))}
        </div>
      )}
    </section>
  );
}

function Stat({ href, label, value, note, warn }: { href: string; label: string; value: string; note: string; warn?: boolean }) {
  return (
    <a href={href} className="flex min-w-0 flex-col gap-1 bg-surface px-6 py-5 hover:bg-muted/50">
      <span className="text-footnote text-fg-muted">{label}</span>
      <span className="flex items-center gap-2 text-title3 font-semibold tracking-tight">
        {value}
        {warn && <span className="size-2 rounded-full bg-warn" aria-label="atenção" />}
      </span>
      <span className="truncate text-footnote text-fg-muted">{note}</span>
    </a>
  );
}

// canal, fila, lives e gasto numa linha so
function Summary({ pub }: { pub: Publish | undefined }) {
  const state = useLanceState();
  const d = state.data;
  const lives = (d?.streams || []).filter((s) => s.status === "active");
  const onAir = lives.filter((s) => s.live);
  const usd = d?.cost?.hoje?.usd ?? 0;
  const brl = usd * (d?.cost?.brl || 5.4);
  const a = pub?.auto;
  const days = a?.queue_days ?? 0;

  const canal = !pub
    ? "…"
    : !pub.account.ready
      ? "YouTube não conectado"
      : !a?.on
        ? "Publicar sozinho desligado"
        : a.next_at[0]
          ? `Próximo às ${hm(a.next_at[0])}`
          : "Nenhum aprovado na fila";

  return (
    <section
      aria-label="Resumo do dia"
      className="grid grid-cols-2 gap-px overflow-hidden rounded-[22px] bg-line lg:grid-cols-4"
    >
      <Stat
        href="#/publicacao"
        label="No canal hoje"
        value={pub ? `${pub.quota.used_today} de ${a?.on ? a.daily_max : `~${pub.quota.limit}`}` : "…"}
        note={canal}
      />
      <Stat
        href="#/publicacao"
        label="Fila do canal"
        value={a?.waiting ? plural(days, "dia", "dias") : "vazia"}
        note={a?.waiting ? plural(a.waiting, "aprovado esperando", "aprovados esperando") : "Aprove clipes para encher"}
        warn={days > QUEUE_WARN_DAYS}
      />
      <Stat
        href="#/ao-vivo"
        label="Lives"
        value={`${onAir.length} de ${lives.length}`}
        note={onAir.length ? `No ar: ${onAir.map((s) => s.slug).join(", ")}` : "Nenhuma no ar agora"}
      />
      <Stat
        href="#/custos"
        label="Gasto hoje"
        value={brl.toLocaleString("pt-BR", { style: "currency", currency: "BRL" })}
        note={`US$ ${usd.toFixed(2)}`}
      />
    </section>
  );
}

function SectionHead({ id, title, href, link }: { id: string; title: string; href: string; link: string }) {
  return (
    <div className="flex items-baseline justify-between px-1">
      <h2 id={id} className="text-title3 font-semibold tracking-tight">
        {title}
      </h2>
      <a href={href} className="text-accent-text hover:opacity-80">
        {link}
      </a>
    </div>
  );
}

// os proximos que o publicar sozinho manda, com o horario de cada um
function NextUp({ pub }: { pub: Publish | undefined }) {
  if (!pub?.auto.on || !pub.account.ready) return null;
  const rows = pub.auto.next_ids
    .map((id, i) => ({ clip: pub.ready.find((c) => c.id === id), at: pub.auto.next_at[i] }))
    .filter((r) => r.clip && r.at)
    .slice(0, 4);
  if (!rows.length) return null;
  return (
    <section aria-labelledby="prox" className="space-y-3">
      <SectionHead id="prox" title="Próximos no canal" href="#/publicacao" link="Ver fila" />
      <ul className="divide-y divide-line overflow-hidden rounded-[22px] bg-surface">
        {rows.map(({ clip, at }) => (
          <li key={clip!.id}>
            <a href="#/publicacao" className="flex min-h-14 items-center gap-4 py-2 pl-5 pr-4 sm:gap-5 sm:pl-6 sm:pr-5 hover:bg-muted/50">
              <span className="shrink-0 whitespace-nowrap font-semibold tabular-nums sm:w-28">{hm(at!)}</span>
              <span className="min-w-0 flex-1 truncate">{clip!.title}</span>
              <span className="hidden text-footnote text-fg-muted sm:inline">{clip!.slug}</span>
              <svg width="8" height="14" viewBox="0 0 8 14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" className="shrink-0 opacity-35">
                <path d="m1 1 6 6-6 6" />
              </svg>
            </a>
          </li>
        ))}
      </ul>
    </section>
  );
}

// o que falta configurar; uma linha so quando esta tudo pronto
function Steps() {
  const q = useSetup();
  const s = q.data;
  const missing = s ? s.steps.filter((x) => !x.done && !x.optional).length : 0;
  const [open, setOpen] = useState(false);
  if (!s) return null;
  const show = open || missing > 0;
  if (!show)
    return (
      <p className="px-1 text-footnote text-fg-muted">
        Tudo pronto para cortar.{" "}
        <button onClick={() => setOpen(true)} className="underline">
          Ver o checklist
        </button>
      </p>
    );
  return (
    <section className="space-y-4 rounded-[22px] bg-surface p-6">
      <div className="flex flex-wrap items-center gap-3">
        <div className="min-w-0 flex-1">
          <h2 className="text-headline font-semibold">
            {s.ready ? "Tudo pronto para cortar" : `Falta${missing === 1 ? "" : "m"} ${missing} passo${missing === 1 ? "" : "s"}`}
          </h2>
          <p className="text-footnote text-fg-muted">
            {s.done} de {s.total} prontos. Os opcionais podem ficar para depois.
          </p>
        </div>
        {s.ready && (
          <button onClick={() => setOpen(false)} className="h-9 rounded-full bg-muted px-4 font-medium">
            Esconder
          </button>
        )}
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-muted" role="progressbar" aria-valuenow={s.done} aria-valuemax={s.total}>
        <div className="h-full bg-accent" style={{ width: `${(s.done / Math.max(1, s.total)) * 100}%` }} />
      </div>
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
                <p className="text-footnote text-fg-muted">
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
      <p className="text-footnote text-fg-muted">
        Chaves de API ficam no arquivo .env, que o painel nunca lê de volta. Depois de mudar o .env, feche e abra o lance.
      </p>
    </section>
  );
}

function Recent({ clips }: { clips: Clip[] }) {
  if (!clips.length) return null;
  return (
    <section aria-labelledby="ult" className="space-y-3">
      <SectionHead id="ult" title="Últimos clipes" href="#/clipes" link="Ver todos" />
      <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 lg:grid-cols-6">
        {clips.map((c) => (
          <a key={c.id} href="#/clipes" className="group space-y-2">
            <div className="relative aspect-[9/16] overflow-hidden rounded-[14px] bg-muted">
              {c.has_thumb && (
                <img
                  src={c.thumb_url}
                  alt=""
                  loading="lazy"
                  className="h-full w-full object-cover transition-transform duration-300 group-hover:scale-[1.03]"
                />
              )}
              <span className="absolute left-2 top-2 rounded-full bg-black/60 px-2 text-footnote font-semibold text-white">
                {c.score.toFixed(1).replace(".", ",")}
              </span>
            </div>
            <span className="line-clamp-2 block font-medium leading-snug">{c.title || c.hook || `Clipe ${c.id}`}</span>
            <span className="block text-footnote text-fg-muted">
              {c.slug} · {short(c.when)}
            </span>
          </a>
        ))}
      </div>
    </section>
  );
}

export function Inicio() {
  const state = useLanceState();
  const pub = usePublish().data;
  const d = state.data;
  const pending = d?.review_pending ?? 0;
  const clips = d?.clips || [];

  return (
    <Page title={greeting()} sub={today()}>
      <div className="space-y-10">
        <Review pending={pending} clips={clips} />
        <Summary pub={pub} />
        <div className="space-y-4">
          <Steps />
          <div className="flex flex-wrap gap-3">
            <a href="#/ao-vivo?add" className={`${pill} bg-muted font-medium hover:bg-line`}>
              Acompanhar uma live
            </a>
            <a href="#/ao-vivo?vod" className={`${pill} bg-muted font-medium hover:bg-line`}>
              Cortar um vídeo que já passou
            </a>
          </div>
        </div>
        <NextUp pub={pub} />
        <Recent clips={clips.slice(0, 6)} />
      </div>
    </Page>
  );
}
