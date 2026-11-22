import { useLanceState } from "../api";
import type { Parts } from "../api";
import { Compilado } from "../Compilado";
import { Card, Empty, Page, Score } from "../ui";

const PARTS: (keyof Parts)[] = ["gancho", "momento", "visual", "energia", "ritmo"];

function PartsRow({ parts }: { parts: Parts }) {
  const items = PARTS.filter((k) => parts?.[k] !== undefined);
  if (!items.length) return null;
  return (
    <div className="flex flex-wrap gap-1">
      {items.map((k) => {
        const v = parts[k]!;
        const tone = v >= 7 ? "text-live" : v < 5 ? "text-danger" : "text-fg-muted";
        return (
          <span key={k} className={`rounded-md bg-muted px-1.5 py-0.5 text-[11px] ${tone}`}>
            {k} {v}
          </span>
        );
      })}
    </div>
  );
}

export function Clipes() {
  const state = useLanceState();
  const clips = state.data?.clips || [];
  const fb = state.data?.feedback;
  const sub = fb?.rated
    ? `precisão ${Math.round((fb.precision || 0) * 100)}% · ${fb.good} bons · ${fb.bad} ruins`
    : "Tudo o que saiu.";

  return (
    <Page title="Clipes" sub={sub}>
      <Card title="Melhores da live">
        <Compilado slugs={[...new Set(clips.map((c) => c.slug).filter(Boolean) as string[])]} />
      </Card>
      {clips.length === 0 ? (
        <Empty>Nenhum clipe ainda.</Empty>
      ) : (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {clips.map((c) => (
            <article key={c.id} className="overflow-hidden rounded-xl border border-line bg-surface">
              <a
                href={c.video_url || undefined}
                target="_blank"
                rel="noreferrer"
                className="block aspect-[9/16] bg-muted"
              >
                {c.has_thumb && <img src={c.thumb_url} alt="" loading="lazy" className="h-full w-full object-cover" />}
              </a>
              <div className="space-y-1.5 p-3">
                <div className="flex items-center gap-2">
                  <Score value={c.score} />
                  <span className="text-[11px] text-fg-subtle">
                    {c.layout} · #{c.id} · {c.when}
                  </span>
                </div>
                <p className="font-semibold leading-snug">{c.title || "—"}</p>
                {c.hook && <p className="text-[12px] font-semibold text-accent-text">{c.hook}</p>}
                <PartsRow parts={c.parts} />
              </div>
            </article>
          ))}
        </div>
      )}
    </Page>
  );
}
