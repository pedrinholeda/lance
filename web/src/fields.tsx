// campos de formulario compartilhados (Configuracoes e Montagem)
import { useState } from "react";
import type { Config } from "./api";

export type Opt = [string, string];
export type Field =
  | { p: string; l: string; t: "num"; min: number; max: number; step?: number; unit?: string }
  | { p: string; l: string; t: "bool" }
  | { p: string; l: string; t: "sel"; opts: Opt[] }
  | { p: string; l: string; t: "text"; ph?: string }
  | { p: string; l: string; t: "color"; ass?: boolean; fallback?: string }
  | { p: string; l: string; t: "list"; ph?: string }
  | { p: string; l: string; t: "hours" };

export const CORNERS: Opt[] = [
  ["tr", "topo direito"],
  ["tl", "topo esquerdo"],
  ["br", "baixo direito"],
  ["bl", "baixo esquerdo"],
];

export function get(cfg: Config | undefined, path: string): unknown {
  return path.split(".").reduce<unknown>((o, k) => (o && typeof o === "object" ? (o as Config)[k] : undefined), cfg);
}

// {"a.b": 1} -> {a: {b: 1}}: o servidor mescla isso por cima do config.json
export function nest(changes: Record<string, unknown>): Config {
  const out: Config = {};
  for (const [path, value] of Object.entries(changes)) {
    const keys = path.split(".");
    let node = out;
    keys.slice(0, -1).forEach((k) => {
      node[k] = (node[k] as Config) || {};
      node = node[k] as Config;
    });
    node[keys[keys.length - 1]] = value;
  }
  return out;
}

// vazio e ausente contam como iguais: apagar um texto que nao existia nao e mudanca
export const blank = (v: unknown) => (v == null ? "" : v);
export const same = (a: unknown, b: unknown) => JSON.stringify(blank(a)) === JSON.stringify(blank(b));
// cor da legenda no formato do ASS (&HAABBGGRR) -> #RRGGBB; ja em #RRGGBB, igual
export function assToHex(v: unknown, fallback = "#FFFFFF"): string {
  const s = String(v || "");
  const m = /^&H(?:[0-9a-f]{2})?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(s);
  if (m) return `#${m[3]}${m[2]}${m[1]}`.toUpperCase();
  return /^#[0-9a-f]{6}$/i.test(s) ? s.toUpperCase() : fallback;
}

export const toHex = (v: unknown) => "#" + String(v || "0xFFD400").replace(/^0x/i, "").slice(-6);
export const fromHex = (h: string) => "0x" + h.replace("#", "").toUpperCase();

export function parseHours(raw: string): number[] {
  const hs = raw
    .split(/[,\s]+/)
    .map((x) => parseInt(x, 10))
    .filter((h) => Number.isInteger(h) && h >= 0 && h <= 23);
  return [...new Set(hs)].sort((a, b) => a - b);
}

const input =
  "w-full rounded-lg border border-line bg-bg px-3 py-2 outline-none focus:border-fg-subtle";

export function Control({ f, value, onChange }: { f: Field; value: unknown; onChange: (v: unknown) => void }) {
  switch (f.t) {
    case "bool":
      return (
        <button
          type="button"
          role="switch"
          aria-checked={!!value}
          aria-label={f.l}
          onClick={() => onChange(!value)}
          className={`relative h-6 w-10 shrink-0 rounded-full transition-colors ${value ? "bg-accent" : "bg-muted"}`}
        >
          <span
            className={`absolute top-0.5 size-5 rounded-full bg-surface shadow transition-all ${value ? "left-[18px]" : "left-0.5"}`}
          />
        </button>
      );
    case "sel":
      return (
        <select className={input} value={String(value ?? f.opts[0][0])} onChange={(e) => onChange(e.target.value)} aria-label={f.l}>
          {f.opts.map(([v, l]) => (
            <option key={v} value={v}>
              {l}
            </option>
          ))}
        </select>
      );
    case "num":
      return (
        <div className="flex items-center gap-2">
          <input
            type="number"
            className={`${input} tabular-nums`}
            value={value == null ? "" : String(value)}
            min={f.min}
            max={f.max}
            step={f.step ?? 1}
            aria-label={f.l}
            onChange={(e) => onChange(e.target.value === "" ? f.min : Number(e.target.value))}
          />
          <span className="w-8 shrink-0 text-footnote text-fg-subtle">{f.unit}</span>
        </div>
      );
    case "color":
      return (
        <div className="flex items-center gap-2">
          <input
            type="color"
            className="h-9 w-12 cursor-pointer rounded-lg border border-line bg-bg"
            value={f.ass ? assToHex(value, f.fallback) : toHex(value)}
            aria-label={f.l}
            onChange={(e) => onChange(f.ass ? e.target.value.toUpperCase() : fromHex(e.target.value))}
          />
          <span className="text-fg-muted tabular-nums">
            {(f.ass ? assToHex(value, f.fallback) : toHex(value)).toUpperCase()}
          </span>
        </div>
      );
    case "list":
      return (
        <TextCommit
          value={((value as string[]) || []).join(", ")}
          ph={f.ph}
          label={f.l}
          onCommit={(raw) => onChange(raw.split(",").map((x) => x.trim()).filter(Boolean))}
        />
      );
    case "hours":
      return (
        <TextCommit
          value={((value as number[]) || []).join(", ")}
          ph="ex.: 12, 19, 21 (vazio publica na hora)"
          label={f.l}
          onCommit={(raw) => onChange(parseHours(raw))}
        />
      );
    default:
      return (
        <input
          className={input}
          value={String(value ?? "")}
          placeholder={f.ph}
          aria-label={f.l}
          onChange={(e) => onChange(e.target.value)}
        />
      );
  }
}

// listas: deixa digitar livre e so converte ao sair do campo
export function TextCommit({ value, ph, label, onCommit }: { value: string; ph?: string; label: string; onCommit: (v: string) => void }) {
  const [draft, setDraft] = useState<string | null>(null);
  return (
    <input
      className={input}
      value={draft ?? value}
      placeholder={ph}
      aria-label={label}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={() => {
        if (draft !== null) onCommit(draft);
        setDraft(null);
      }}
    />
  );
}
