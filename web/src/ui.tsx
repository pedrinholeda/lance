import type { ReactNode } from "react";

export function Card({ title, children, right }: { title?: string; children: ReactNode; right?: ReactNode }) {
  return (
    <section className="rounded-xl border border-line bg-surface">
      {title && (
        <header className="flex items-center justify-between border-b border-line px-4 py-3">
          <h2 className="text-[13px] font-semibold">{title}</h2>
          {right}
        </header>
      )}
      <div className="p-4">{children}</div>
    </section>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="py-6 text-center text-fg-subtle">{children}</p>;
}

export function Page({ title, children, sub }: { title: string; children: ReactNode; sub?: string }) {
  return (
    <div className="mx-auto w-full max-w-6xl space-y-4 px-4 py-6 md:px-8">
      <div>
        <h1 className="text-[22px] font-bold">{title}</h1>
        {sub && <p className="mt-1 text-fg-muted">{sub}</p>}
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
