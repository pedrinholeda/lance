import type { ReactNode } from "react";
import { useTask } from "./api";

// "hoje 18:00", "amanhã 09:00" ou "10/12 15:00"
export function when(ts: number) {
  const d = new Date(ts * 1000);
  const today = new Date();
  const tomorrow = new Date(today.getTime() + 86400000);
  const hm = d.toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit" });
  if (d.toDateString() === today.toDateString()) return `hoje ${hm}`;
  if (d.toDateString() === tomorrow.toDateString()) return `amanhã ${hm}`;
  return `${d.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit" })} ${hm}`;
}

export function Card({ title, children, right }: { title?: string; children: ReactNode; right?: ReactNode }) {
  return (
    <section className="rounded-[20px] bg-surface">
      {title && (
        <header className="flex items-center justify-between gap-3 px-5 pt-5">
          <h2 className="text-headline font-semibold">{title}</h2>
          {right}
        </header>
      )}
      <div className="p-5">{children}</div>
    </section>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="py-6 text-center text-fg-subtle">{children}</p>;
}

export function Page({ title, children, sub }: { title: string; children: ReactNode; sub?: string }) {
  return (
    <div className="mx-auto w-full max-w-6xl space-y-6 px-4 py-10 md:px-14">
      <div>
        <h1 className="text-title1 font-bold tracking-tight">{title}</h1>
        {sub && <p className="mt-1 text-body text-fg-muted">{sub}</p>}
      </div>
      {children}
    </div>
  );
}

export function Score({ value }: { value: number }) {
  return (
    <span className="rounded-md bg-accent px-1.5 py-0.5 text-footnote font-bold text-[#141414]">
      {value.toFixed(1)}
    </span>
  );
}

// barra de andamento de uma tarefa no servidor (refazer clipe, compilado)
export function TaskBar({ taskKey, active, label }: { taskKey: string; active: boolean; label?: string }) {
  const t = useTask(taskKey, active);
  if (!active) return null;
  const pct = Math.round((t?.pct ?? 0) * 100);
  const left = t && t.pct > 0.05 ? Math.max(0, Math.round((t.elapsed / t.pct) * (1 - t.pct))) : null;
  return (
    <div role="status" aria-live="polite" className="space-y-1.5">
      <div className="flex justify-between text-footnote text-fg-muted">
        <span>{t ? label || t.label : "começando…"}</span>
        <span>
          {pct}%{left !== null ? ` · falta ~${left}s` : ""}
        </span>
      </div>
      <div
        className="h-2 overflow-hidden rounded-full bg-muted"
        role="progressbar"
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div className="h-full rounded-full bg-accent transition-[width] duration-500" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}
