import type { ReactNode } from "react";

export function Card({ title, children, right }: { title?: string; children: ReactNode; right?: ReactNode }) {
  return (
    <section className="rounded-2xl border border-line bg-surface">
      {title && (
        <header className="flex items-center justify-between gap-3 px-5 pt-5">
          <h2 className="text-[16px] font-semibold">{title}</h2>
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
    <div className="mx-auto w-full max-w-6xl space-y-5 px-4 py-8 md:px-10">
      <div>
        <h1 className="font-display text-[30px] font-bold tracking-tight">{title}</h1>
        {sub && <p className="mt-1 text-[15px] text-fg-muted">{sub}</p>}
      </div>
      {children}
    </div>
  );
}

export function Score({ value }: { value: number }) {
  return (
    <span className="rounded-md bg-accent px-1.5 py-0.5 text-[12px] font-bold text-[#141414]">
      {value.toFixed(1)}
    </span>
  );
}
