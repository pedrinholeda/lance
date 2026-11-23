import { useState } from "react";
import { useCosts } from "../api";
import type { Costs } from "../api";
import { Card, Empty } from "../ui";

function money(usd: number, rate: number) {
  return {
    usd: usd < 0.01 && usd > 0 ? `US$ ${usd.toFixed(4)}` : `US$ ${usd.toFixed(2)}`,
    brl: `R$ ${(usd * rate).toFixed(2).replace(".", ",")}`,
  };
}

function Stat({ label, usd, rate, note }: { label: string; usd: number; rate: number; note?: string }) {
  const m = money(usd, rate);
  return (
    <div className="rounded-xl border border-line bg-surface p-4">
      <div className="text-[12px] text-fg-subtle">{label}</div>
      <div className="mt-1 text-[20px] font-bold">{m.usd}</div>
      <div className="text-[12px] text-fg-muted">
        {m.brl}
        {note ? ` · ${note}` : ""}
      </div>
    </div>
  );
}

function Days({ data }: { data: Costs }) {
  const max = Math.max(...data.by_day.map((d) => d.usd), 0.0001);
  return (
    <div className="flex h-36 items-end gap-1" role="img" aria-label="gasto por dia">
      {data.by_day.map((d) => (
        <div key={d.day} className="group flex flex-1 flex-col items-center gap-1">
          <div
            className="w-full rounded-t-md bg-accent"
            style={{ height: `${Math.max(2, (d.usd / max) * 120)}px`, opacity: d.usd ? 1 : 0.25 }}
            title={`${d.day}: US$ ${d.usd.toFixed(3)} · ${d.clips} clipes`}
          />
          <span className="text-[10px] text-fg-subtle">{d.day.slice(8)}</span>
        </div>
      ))}
    </div>
  );
}

function Rows({ items, rate }: { items: { name: string; usd: number }[]; rate: number }) {
  const total = items.reduce((a, b) => a + b.usd, 0) || 1;
  if (!items.length) return <Empty>Sem gasto no período.</Empty>;
  return (
    <ul className="space-y-2">
      {items.map((it) => (
        <li key={it.name}>
          <div className="flex justify-between">
            <span>{it.name}</span>
            <span className="text-fg-muted">
              {money(it.usd, rate).usd} · {Math.round((it.usd / total) * 100)}%
            </span>
          </div>
          <div className="mt-1 h-1.5 overflow-hidden rounded-full bg-muted">
            <div className="h-full bg-accent" style={{ width: `${(it.usd / total) * 100}%` }} />
          </div>
        </li>
      ))}
    </ul>
  );
}

// o corpo da tela de gastos: mora numa aba de Ajustes
export function CustosBody() {
  const [days, setDays] = useState(14);
  const q = useCosts(days);
  const c = q.data;

  return (
    <div className="space-y-5">
      <p className="text-fg-muted">Quanto cada parte gasta. Refazer vídeo, prévia e edição não gastam API.</p>
      <div className="flex gap-1 self-start rounded-lg bg-muted p-1">
        {[7, 14, 30].map((d) => (
          <button
            key={d}
            onClick={() => setDays(d)}
            className={`rounded-md px-3 py-1.5 text-[12px] ${days === d ? "bg-surface font-semibold" : "text-fg-muted"}`}
          >
            {d} dias
          </button>
        ))}
      </div>
      {!c ? (
        <Empty>Carregando…</Empty>
      ) : (
        <>
          {c.budget_hit && (
            <div className="rounded-xl border border-danger px-4 py-3 text-danger">
              Orçamento do dia atingido (US$ {c.budget_usd.toFixed(2)}): a triagem está pausada até amanhã. Mude em
              Configurações.
            </div>
          )}
          {c.alert && !c.budget_hit && (
            <div className="rounded-xl border border-warn px-4 py-3 text-warn">
              O gasto de hoje passou do aviso de US$ {c.alert_usd.toFixed(2)}.
            </div>
          )}
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat label="Hoje" usd={c.today_usd} rate={c.brl_per_usd} />
            <Stat label="Últimos 7 dias" usd={c.week_usd} rate={c.brl_per_usd} />
            <Stat label="Total" usd={c.total_usd} rate={c.brl_per_usd} />
            <Stat
              label={`Por clipe ${c.per_clip_basis}`}
              usd={c.per_clip_usd}
              rate={c.brl_per_usd}
              note={`${c.per_clip_basis === "aprovado" ? c.approved : c.clips} no período`}
            />
          </div>
          <Card title={`Por dia · ${c.days} dias`} right={<span className="text-fg-subtle">{money(c.period_usd, c.brl_per_usd).usd}</span>}>
            <Days data={c} />
          </Card>
          <div className="grid gap-3 md:grid-cols-2">
            <Card title="Por etapa">
              <Rows items={c.by_kind.map((k) => ({ name: k.label, usd: k.usd }))} rate={c.brl_per_usd} />
            </Card>
            <Card title="Por live">
              <Rows items={c.by_slug.map((s) => ({ name: s.slug, usd: s.usd }))} rate={c.brl_per_usd} />
            </Card>
          </div>
          {!c.alert_usd && !c.budget_usd && (
            <p className="text-[12px] text-fg-subtle">
              Sem aviso nem orçamento diário. Defina os dois em{" "}
              <a href="#/configuracoes" className="underline">
                Configurações
              </a>
              .
            </p>
          )}
        </>
      )}
    </div>
  );
}
