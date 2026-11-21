import type { Candidate, Signal } from "./api";

// medidor da "mesa de cortes": 2 min de sinal, linha do gate, candidatos como pontos
export function Meter({ signal, candidates }: { signal: Signal | null; candidates: Candidate[] }) {
  if (!signal || !signal.values.length) {
    return <div className="h-10 flex-1 rounded-md bg-muted" title="sem sinal ainda" />;
  }
  const n = signal.values.length;
  const gate = signal.gate ?? 1.3;
  const top = Math.max(gate * 2.2, ...signal.values.map((v) => v ?? 0), 1);
  const H = 40;
  const y = (v: number) => H - (Math.max(0, Math.min(v, top)) / top) * H;
  const start = signal.end - n + 1;
  const dots = candidates.filter((c) => c.peak_ts && c.peak_ts >= start && c.peak_ts <= signal.end);

  return (
    <svg
      viewBox={`0 0 ${n} ${H}`}
      preserveAspectRatio="none"
      className="h-10 flex-1 rounded-md bg-muted"
      role="img"
      aria-label={`sinal dos últimos ${n} segundos, gate em ${gate}`}
    >
      {signal.values.map((v, i) =>
        v == null ? null : (
          <rect
            key={i}
            x={i + 0.1}
            width={0.8}
            y={y(v)}
            height={H - y(v)}
            className={v >= gate ? "fill-accent" : "fill-fg-subtle"}
            opacity={v >= gate ? 1 : 0.55}
          />
        ),
      )}
      <line
        x1={0}
        x2={n}
        y1={y(gate)}
        y2={y(gate)}
        className="stroke-fg-muted"
        strokeWidth={0.6}
        strokeDasharray="2 1.5"
        vectorEffect="non-scaling-stroke"
      />
      {dots.map((c) => (
        // marca vertical (o svg estica na largura: um circulo viraria elipse)
        <rect
          key={c.id}
          x={c.peak_ts! - start - 0.4}
          width={1.8}
          y={0}
          height={5}
          rx={0.4}
          className={c.keep ? "fill-accent" : "fill-fg-muted"}
        >
          <title>
            {c.score.toFixed(1)} · {c.keep ? "virou clipe" : "reprovado"}
          </title>
        </rect>
      ))}
    </svg>
  );
}
