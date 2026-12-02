// pecas do clipe aberto (tela Clipes): notas do juiz, ajustes do video e o post
import { useEffect, useState } from "react";
import { postData, postJson } from "./api";
import type { Clip, ClipFaces, ClipStyle, Parts } from "./api";
import { TaskBar } from "./ui";

const PARTS: (keyof Parts)[] = ["gancho", "momento", "visual", "energia", "ritmo"];


export function Kbd({ children }: { children: string }) {
  return (
    <kbd className="rounded border border-line bg-muted px-1.5 py-0.5 font-mono text-caption text-fg-muted">
      {children}
    </kbd>
  );
}

export function Parts({ parts }: { parts: Parts }) {
  const items = PARTS.filter((k) => parts?.[k] !== undefined);
  if (!items.length) return null;
  return (
    <div className="grid grid-cols-5 gap-1.5">
      {items.map((k) => {
        const v = parts[k]!;
        const tone = v >= 7 ? "text-live" : v < 5 ? "text-danger" : "text-fg";
        return (
          <div key={k} className="rounded-lg bg-muted px-2 py-1.5 text-center">
            <div className={`text-body font-bold ${tone}`}>{v}</div>
            <div className="text-caption text-fg-subtle">{k}</div>
          </div>
        );
      })}
    </div>
  );
}

const HOOK_STYLES: [string, string][] = [
  ["destaque", "destaque"],
  ["classico", "clássico"],
];
const CAPTION_STYLES: [string, string][] = [
  ["contorno", "contorno"],
  ["caixa", "tarja escura"],
];
const FONTS = ["Arial Black", "Archivo Black", "Anton", "Bebas Neue", "Bangers"];
const STYLE_DEFAULT: ClipStyle = { hook_style: "classico", karaoke_style: "contorno", font: "Arial Black" };

function Choice({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: [string, string][];
  value: string;
  onChange: (v: string) => void;
}) {
  return (
    <div>
      <span className="text-footnote text-fg-muted">{label}</span>
      <div
        className="mt-1 grid gap-1 rounded-lg bg-muted p-1"
        style={{ gridTemplateColumns: `repeat(${options.length}, minmax(0, 1fr))` }}
      >
        {options.map(([v, l]) => (
          <button
            key={v}
            onClick={() => onChange(v)}
            aria-pressed={value === v}
            className={`rounded-md py-1.5 text-footnote ${value === v ? "bg-surface font-semibold" : "text-fg-muted"}`}
          >
            {l}
          </button>
        ))}
      </div>
    </div>
  );
}

const LAYOUTS: [string, string][] = [
  ["stack", "empilhado"],
  ["pip", "janela"],
  ["face", "rosto"],
  ["game", "jogo"],
];

function secs(s: number) {
  return `${Math.max(0, s).toFixed(1).replace(".", ",")}s`;
}

function fmt(d: number) {
  if (Math.abs(d) < 0.05) return "0s";
  return `${d > 0 ? "+" : "−"}${Math.abs(d).toFixed(1).replace(".", ",")}s`;
}

// camera errada: um frame do clipe com os rostos; tocar no certo refaz e ensina o canal
function CameraPicker({ clip, onSaved }: { clip: Clip; onSaved: () => void }) {
  const [data, setData] = useState<ClipFaces | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState("");
  useEffect(() => {
    setData(null);
    setMsg("");
  }, [clip.id]);

  async function open() {
    setBusy("abrindo");
    setMsg("");
    const r = await postData<ClipFaces>(`/api/clip/${clip.id}/faces`, {});
    setBusy(null);
    if (!r.ok || !r.data) return setMsg(r.error || "não deu para abrir");
    setData(r.data);
    if (!r.data.faces.length) setMsg("nenhum rosto neste frame");
  }

  async function pick(i: number) {
    setBusy("refazendo");
    setMsg("refazendo com a câmera nova… (sem custo de API)");
    const r = await postJson(`/api/clip/${clip.id}/camera`, { face: i });
    setBusy(null);
    setMsg(r.ok ? "pronto: os próximos clipes deste canal já reconhecem esse rosto" : r.error || "falhou");
    if (r.ok) {
      setData(null);
      onSaved();
    }
  }

  if (!data) {
    return (
      <div className="flex items-center gap-3">
        <button
          onClick={open}
          disabled={busy !== null}
          className="rounded-lg border border-line px-3 py-1.5 text-footnote disabled:opacity-50"
        >
          {busy === "abrindo" ? "procurando rostos…" : "Câmera errada? Escolher o rosto"}
        </button>
        <span className="text-footnote text-fg-subtle">{msg}</span>
      </div>
    );
  }
  const redoing = <TaskBar taskKey={`clip:${clip.id}`} active={busy === "refazendo"} label="refazendo com a câmera nova" />;
  const src = `${data.image}?t=${clip.id}-${data.faces.length}-${data.width}`;
  return (
    <div className="space-y-2">
      {redoing}
      <p className="text-footnote text-fg-muted">Toque no rosto do streamer.</p>
      <div className="relative overflow-hidden rounded-lg">
        <img src={src} alt="frame do clipe" className="block w-full" />
        {data.faces.map((f) => (
          <button
            key={f.i}
            onClick={() => pick(f.i)}
            disabled={busy !== null}
            aria-label={`rosto ${f.i + 1}${f.current ? ", câmera atual" : ""}`}
            className={`absolute rounded-md border-2 ${f.current ? "border-accent" : "border-white"} bg-black/10 hover:bg-accent/30`}
            style={{
              left: `${f.x * 100}%`,
              top: `${f.y * 100}%`,
              width: `${f.w * 100}%`,
              height: `${f.h * 100}%`,
            }}
          >
            <span className="absolute -top-5 left-0 rounded bg-black/70 px-1 text-caption text-white">
              {f.i + 1}
              {f.match != null && f.match >= 0.4 ? " · streamer" : ""}
            </span>
          </button>
        ))}
      </div>
      <div className="flex flex-wrap gap-2">
        {data.faces.map((f) => {
          // recorte do rosto (2x o tamanho dele) direto do frame, como miniatura
          const T = 72;
          const side = Math.max(f.w * data.width, f.h * data.height) * 2;
          const x0 = (f.x + f.w / 2) * data.width - side / 2;
          const y0 = (f.y + f.h / 2) * data.height - side / 2;
          const k = T / side;
          return (
            <button
              key={f.i}
              onClick={() => pick(f.i)}
              disabled={busy !== null}
              className={`relative overflow-hidden rounded-lg border-2 ${f.current ? "border-accent" : "border-line"} disabled:opacity-50`}
              style={{
                width: T,
                height: T,
                backgroundImage: `url("${src}")`,
                backgroundSize: `${data.width * k}px ${data.height * k}px`,
                backgroundPosition: `${-x0 * k}px ${-y0 * k}px`,
              }}
              aria-label={`escolher o rosto ${f.i + 1}`}
            >
              <span className="absolute bottom-0 left-0 rounded-tr bg-black/70 px-1 text-caption text-white">
                {f.i + 1}
              </span>
            </button>
          );
        })}
      </div>
      <div className="flex items-center gap-3">
        <button onClick={() => setData(null)} className="text-footnote text-fg-muted underline">
          cancelar
        </button>
        <span className="text-footnote text-fg-subtle">
          {msg || (data.refs ? `${data.refs} foto(s) de referência deste canal` : "amarelo = câmera atual")}
        </span>
      </div>
    </div>
  );
}

// titulo, legenda e hashtags do que vai para o YouTube: muda o texto, nao o video
export function PostEditor({ clip, onSaved }: { clip: Clip; onSaved: () => void }) {
  const [title, setTitle] = useState(clip.title || "");
  const [caption, setCaption] = useState(clip.caption || "");
  const [tags, setTags] = useState(clip.hashtags || "");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  useEffect(() => {
    setTitle(clip.title || "");
    setCaption(clip.caption || "");
    setTags(clip.hashtags || "");
    setMsg("");
  }, [clip.id, clip.title, clip.caption, clip.hashtags]);

  const changed = title !== (clip.title || "") || caption !== (clip.caption || "") || tags !== (clip.hashtags || "");

  // a IA le a fala do clipe e propoe o post; so salva quando voce clicar em salvar
  async function suggest() {
    setBusy(true);
    setMsg("a IA está lendo o clipe…");
    const r = await postData<{ title: string; caption: string; hashtags: string[] }>(`/api/clip/${clip.id}/suggest`, {});
    setBusy(false);
    if (!r.ok || !r.data) return setMsg(r.error || "a IA não respondeu");
    setTitle(r.data.title);
    if (r.data.caption) setCaption(r.data.caption);
    if (r.data.hashtags.length) setTags(r.data.hashtags.join(" "));
    setMsg("sugestão da IA: revise e salve");
  }

  async function save() {
    setBusy(true);
    const r = await postJson(`/api/clip/${clip.id}/post`, { title, caption, hashtags: tags });
    setBusy(false);
    setMsg(r.ok ? "salvo" : r.error || "falhou");
    if (r.ok) onSaved();
  }

  const field = "mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2";
  return (
    <div className="space-y-3">
      <label className="block">
        <span className="flex justify-between text-footnote text-fg-muted">
          Título <span className="text-fg-subtle">{title.length}/100</span>
        </span>
        <input value={title} onChange={(e) => setTitle(e.target.value)} maxLength={100} className={field} />
      </label>
      <label className="block">
        <span className="text-footnote text-fg-muted">Legenda</span>
        <textarea
          value={caption}
          onChange={(e) => setCaption(e.target.value)}
          maxLength={2000}
          rows={3}
          className={`${field} resize-y`}
        />
      </label>
      <label className="block">
        <span className="text-footnote text-fg-muted">Hashtags</span>
        <input
          value={tags}
          onChange={(e) => setTags(e.target.value)}
          placeholder="#gta6 #cortes"
          className={`${field} text-info`}
        />
      </label>
      {/^\s*Corte \d{6}/.test(title) && (
        <p className="text-footnote text-warn">
          Título provisório: a fila automática não publica este clipe até ele ganhar um título.
        </p>
      )}
      <div className="flex flex-wrap items-center gap-3">
        <button onClick={suggest} disabled={busy} className="rounded-lg border border-line px-3 py-1.5 disabled:opacity-50">
          Sugerir com IA
        </button>
        {changed && (
          <button
            onClick={save}
            disabled={busy || !title.trim()}
            className="rounded-lg border border-line px-3 py-1.5 font-semibold disabled:opacity-50"
          >
            salvar texto
          </button>
        )}
        <span className="text-footnote text-fg-subtle">{msg}</span>
      </div>
    </div>
  );
}

export function Editor({ clip, onSaved }: { clip: Clip; onSaved: () => void }) {
  const [hook, setHook] = useState(clip.hook || "");
  const [cta, setCta] = useState(clip.cta || "");
  const [dStart, setDStart] = useState(0);
  const [dEnd, setDEnd] = useState(0);
  const [layout, setLayout] = useState(clip.edit_layout || clip.layout);
  const saved = clip.style || STYLE_DEFAULT;
  const [style, setStyle] = useState<ClipStyle>(saved);
  // linhas da legenda que a pessoa mudou: indice -> texto novo ("" apaga a linha)
  const [lines, setLines] = useState<Record<number, string>>({});
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");
  useEffect(() => {
    setHook(clip.hook || "");
    setCta(clip.cta || "");
    setDStart(0);
    setDEnd(0);
    setLayout(clip.edit_layout || clip.layout);
    setStyle(clip.style || STYLE_DEFAULT);
    setLines({});
    setMsg("");
  }, [clip.id, clip.hook, clip.cta, clip.edit_layout, clip.layout, clip.style]);
  const styleChanged = (Object.keys(style) as (keyof ClipStyle)[]).filter((k) => style[k] !== saved[k]);

  const cut = clip.cut;
  const changed =
    hook !== (clip.hook || "") ||
    cta !== (clip.cta || "") ||
    dStart !== 0 ||
    dEnd !== 0 ||
    Object.keys(lines).length > 0 ||
    styleChanged.length > 0 ||
    layout !== (clip.edit_layout || clip.layout);

  // passo de 0,5s, sem sair da margem guardada na fonte e com clipe de pelo menos 5s
  function moveStart(step: number) {
    if (!cut) return;
    const next = cut.start_delta + dStart + step;
    const length = cut.length - (dStart + step) + dEnd;
    if (length < 5) return setMsg("o clipe precisa de pelo menos 5s");
    if (next < cut.min_start_delta - 0.01)
      return setMsg(`chegou no limite: a fonte guardou só ${secs(-cut.min_start_delta)} antes do início`);
    setMsg("");
    setDStart(dStart + step);
  }
  function moveEnd(step: number) {
    if (!cut) return;
    const next = cut.end_delta + dEnd + step;
    const length = cut.length - dStart + dEnd + step;
    if (length < 5) return setMsg("o clipe precisa de pelo menos 5s");
    if (next > cut.max_end_delta + 0.01)
      return setMsg(`chegou no limite: a fonte guardou só ${secs(cut.max_end_delta)} depois do fim`);
    setMsg("");
    setDEnd(dEnd + step);
  }

  async function save() {
    setBusy(true);
    setMsg("refazendo o vídeo… (sem custo de API)");
    const body: Record<string, unknown> = { hook, show_hook: !!hook.trim(), cta, show_cta: !!cta.trim() };
    if (dStart) body.cut_start = dStart;
    if (dEnd) body.cut_end = dEnd;
    if (layout !== (clip.edit_layout || clip.layout)) body.layout = layout;
    const edited = Object.entries(lines).map(([i, text]) => ({ i: Number(i), text }));
    if (edited.length) body.lines = edited;
    if (styleChanged.length) body.style = Object.fromEntries(styleChanged.map((k) => [k, style[k]]));
    const r = await postJson(`/api/clip/${clip.id}/edit`, body);
    setBusy(false);
    setMsg(r.ok ? "pronto" : r.error || "falhou");
    if (r.ok) {
      setDStart(0);
      setDEnd(0);
      setLines({});
      onSaved();
    }
  }

  if (!clip.editable) {
    return <p className="text-footnote text-fg-subtle">Clipe de antes da edição: não dá para refazer.</p>;
  }
  const extended = cut ? cut.start_delta + dStart < 0 || cut.end_delta + dEnd > 0 : false;
  return (
    <div className="space-y-3">
      <label className="block">
        <span className="flex justify-between text-footnote text-fg-muted">
          Gancho na tela
          <span className="text-fg-subtle">complemento opcional entre parênteses no fim · {hook.length}/56</span>
        </span>
        <input
          value={hook}
          onChange={(e) => setHook(e.target.value)}
          maxLength={120}
          className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2"
        />
      </label>
      <label className="block">
        <span className="text-footnote text-fg-muted">Chamada</span>
        <input
          value={cta}
          onChange={(e) => setCta(e.target.value)}
          maxLength={120}
          placeholder="vazio = sem chamada"
          className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2"
        />
      </label>

      {clip.has_face && (
        <div>
          <span className="text-footnote text-fg-muted">Layout</span>
          <div className="mt-1 grid grid-cols-4 gap-1 rounded-lg bg-muted p-1">
            {LAYOUTS.map(([v, l]) => (
              <button
                key={v}
                onClick={() => setLayout(v)}
                className={`rounded-md py-1.5 text-footnote ${layout === v ? "bg-surface font-semibold" : "text-fg-muted"}`}
              >
                {l}
              </button>
            ))}
          </div>
        </div>
      )}

      <CameraPicker clip={clip} onSaved={onSaved} />

      <div className="space-y-2 rounded-xl border border-line p-3">
        <span className="text-body font-semibold">Estilo deste clipe</span>
        <Choice
          label="Gancho"
          options={HOOK_STYLES}
          value={style.hook_style}
          onChange={(v) => setStyle({ ...style, hook_style: v })}
        />
        <Choice
          label="Legenda"
          options={CAPTION_STYLES}
          value={style.karaoke_style}
          onChange={(v) => setStyle({ ...style, karaoke_style: v })}
        />
        <label className="block">
          <span className="text-footnote text-fg-muted">Fonte da legenda</span>
          <select
            value={style.font}
            onChange={(e) => setStyle({ ...style, font: e.target.value })}
            className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2"
          >
            {FONTS.map((f) => (
              <option key={f} value={f} style={{ fontFamily: f }}>
                {f}
              </option>
            ))}
          </select>
        </label>
        <p className="text-footnote text-fg-subtle">Vale só para este clipe. O padrão dos novos fica em Estilo do vídeo.</p>
      </div>

      {!!clip.captions?.length && (
        <div>
          <span className="flex justify-between text-footnote text-fg-muted">
            Legenda
            <span className="text-fg-subtle">mude o texto de uma linha; apagar tudo tira a linha</span>
          </span>
          <ul className="mt-1 max-h-72 space-y-1.5 overflow-y-auto pr-1">
            {clip.captions.map((c) => {
              const value = c.i in lines ? lines[c.i] : c.text;
              const gone = c.i in lines && !lines[c.i].trim();
              return (
                <li key={c.i} className="flex items-center gap-2">
                  <span className="w-10 shrink-0 text-right text-footnote tabular-nums text-fg-subtle">
                    {Math.floor(c.start / 60)}:{String(Math.floor(c.start % 60)).padStart(2, "0")}
                  </span>
                  <input
                    value={value}
                    aria-label={`linha ${c.i + 1} da legenda`}
                    onChange={(e) => {
                      const next = { ...lines };
                      if (e.target.value === c.text) delete next[c.i];
                      else next[c.i] = e.target.value;
                      setLines(next);
                    }}
                    placeholder="(linha apagada)"
                    className={`min-w-0 flex-1 rounded-lg border border-line bg-bg px-2.5 py-1.5 ${gone ? "line-through opacity-60" : ""} ${c.i in lines ? "border-accent" : ""}`}
                  />
                  <button
                    onClick={() => setLines({ ...lines, [c.i]: "" })}
                    aria-label={`apagar a linha ${c.i + 1}`}
                    title="apagar a linha"
                    className="shrink-0 rounded-lg px-2 py-1.5 text-fg-subtle hover:bg-muted hover:text-danger"
                  >
                    ✕
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      )}

      {cut && (
        <div>
          <span className="flex justify-between text-footnote text-fg-muted">
            Corte
            <span className="text-fg-subtle">
              início {fmt(cut.start_delta + dStart)} · fim {fmt(cut.end_delta + dEnd)} ·{" "}
              {(cut.length - dStart + dEnd).toFixed(1).replace(".", ",")}s
            </span>
          </span>
          <div className="mt-1 grid grid-cols-4 gap-1">
            {(
              [
                ["início −0,5s", () => moveStart(-0.5)],
                ["início +0,5s", () => moveStart(0.5)],
                ["fim −0,5s", () => moveEnd(-0.5)],
                ["fim +0,5s", () => moveEnd(0.5)],
              ] as [string, () => void][]
            ).map(([l, fn]) => (
              <button key={l} onClick={fn} className="rounded-lg border border-line py-1.5 text-footnote">
                {l}
              </button>
            ))}
          </div>
          <p className="mt-1 text-caption text-fg-subtle">
            Dá para estender mais {secs(-cut.min_start_delta + cut.start_delta + dStart)} antes e{" "}
            {secs(cut.max_end_delta - cut.end_delta - dEnd)} depois.
          </p>
          {extended && (
            <p className="mt-1 text-caption text-warn">O trecho estendido não tem legenda (não foi transcrito).</p>
          )}
        </div>
      )}

      {(changed || msg) && (
        <div className="flex items-center gap-3">
          {changed && (
            <button
              onClick={save}
              disabled={busy}
              className="rounded-lg border border-line px-3 py-1.5 font-semibold disabled:opacity-50"
            >
              salvar e refazer
            </button>
          )}
          <span className="text-footnote text-fg-subtle">{msg}</span>
        </div>
      )}
      <TaskBar taskKey={`clip:${clip.id}`} active={busy} label="refazendo o vídeo (sem custo de API)" />
    </div>
  );
}
