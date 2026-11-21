import { useQueryClient } from "@tanstack/react-query";
import { useMemo, useState } from "react";
import { postJson, useConfig } from "../api";
import type { Config } from "../api";
import { Card, Empty, Page } from "../ui";

type Opt = [string, string];
type Field =
  | { p: string; l: string; t: "num"; min: number; max: number; step?: number; unit?: string }
  | { p: string; l: string; t: "bool" }
  | { p: string; l: string; t: "sel"; opts: Opt[] }
  | { p: string; l: string; t: "text"; ph?: string }
  | { p: string; l: string; t: "color" }
  | { p: string; l: string; t: "list"; ph?: string }
  | { p: string; l: string; t: "hours" };
type Section = { id: string; title: string; hint?: string; fields: Field[] };

const CORNERS: Opt[] = [
  ["tr", "topo direito"],
  ["tl", "topo esquerdo"],
  ["br", "baixo direito"],
  ["bl", "baixo esquerdo"],
];

// as faixas batem com LIMITS do server.py: o servidor corrige o que vier fora
const SECTIONS: Section[] = [
  {
    id: "deteccao",
    title: "Detecção",
    hint: "Sensibilidade mais alta (peak_z menor) acha mais momentos e gasta mais na triagem.",
    fields: [
      { p: "moments.peak_z", l: "Sensibilidade (peak_z)", t: "num", min: 0.3, max: 4, step: 0.1 },
      { p: "moments.min_sep_s", l: "Separação mínima entre momentos", t: "num", min: 5, max: 300, unit: "s" },
      { p: "moments.context_pre_s", l: "Contexto antes do pico", t: "num", min: 2, max: 60, unit: "s" },
      { p: "moments.context_post_s", l: "Contexto depois do pico", t: "num", min: 5, max: 90, unit: "s" },
      { p: "moments.min_clip_s", l: "Duração mínima", t: "num", min: 5, max: 60, unit: "s" },
      { p: "moments.max_clip_s", l: "Duração máxima", t: "num", min: 10, max: 90, unit: "s" },
    ],
  },
  {
    id: "juiz",
    title: "Juiz",
    hint: "O Jev filtra barato antes; o LLM só escreve gancho e título dos aprovados.",
    fields: [
      { p: "classify.min_score", l: "Nota mínima para virar clipe", t: "num", min: 0, max: 10, step: 0.5 },
      { p: "classify.frames", l: "Frames por análise", t: "num", min: 1, max: 10 },
      { p: "classify.jev.min_score", l: "Jev: nota mínima", t: "num", min: 0, max: 10, step: 0.5 },
      { p: "classify.jev.min_event", l: "Jev: evento mínimo", t: "num", min: 0, max: 1, step: 0.05 },
      { p: "classify.jev.model", l: "Jev: modelo", t: "text" },
    ],
  },
  {
    id: "video",
    title: "Vídeo",
    fields: [
      { p: "render.cam_layout", l: "Layout", t: "sel", opts: [["stack", "empilhado (webcam em cima)"], ["pip", "webcam no canto"]] },
      { p: "render.mode", l: "Enquadramento", t: "sel", opts: [["pad_blur", "barras com desfoque"], ["crop", "corte que segue a ação"]] },
      { p: "render.fps", l: "FPS", t: "num", min: 15, max: 60 },
      { p: "render.crf", l: "Qualidade (crf, menor é melhor)", t: "num", min: 14, max: 32 },
      {
        p: "render.preset",
        l: "Velocidade do x264",
        t: "sel",
        opts: [["ultrafast", "ultrafast"], ["veryfast", "veryfast"], ["fast", "fast"], ["medium", "medium"]],
      },
      { p: "render.blur_sigma", l: "Desfoque do fundo", t: "num", min: 0, max: 60 },
      { p: "render.pip_scale", l: "Webcam no canto: tamanho", t: "num", min: 0.15, max: 0.6, step: 0.01 },
      { p: "render.pip_position", l: "Webcam no canto: posição", t: "sel", opts: CORNERS },
      { p: "render.stack_split", l: "Empilhado: altura da webcam", t: "num", min: 0.25, max: 0.6, step: 0.01 },
    ],
  },
  {
    id: "legenda",
    title: "Legenda e edição",
    fields: [
      { p: "render.burn_subs", l: "Legenda no vídeo", t: "bool" },
      { p: "render.karaoke_size", l: "Tamanho da legenda", t: "num", min: 40, max: 140 },
      { p: "render.karaoke_words", l: "Palavras por vez", t: "num", min: 1, max: 6 },
      { p: "render.caption_censor", l: "Censurar palavrão", t: "bool" },
      { p: "render.hook_caption", l: "Mostrar gancho", t: "bool" },
      { p: "render.hook_size", l: "Tamanho do gancho", t: "num", min: 40, max: 160 },
      { p: "render.hook_s", l: "Gancho na tela", t: "num", min: 1, max: 15, step: 0.5, unit: "s" },
      { p: "render.teaser", l: "Teaser: clímax no começo", t: "bool" },
      { p: "render.cut_silence", l: "Cortar pausas de silêncio", t: "bool" },
      { p: "render.progress_bar", l: "Barra de progresso", t: "bool" },
    ],
  },
  {
    id: "marca",
    title: "Marca",
    hint: "Templates por live e a prévia ficam no painel atual por enquanto.",
    fields: [
      { p: "branding.handle", l: "@ do canal", t: "text", ph: "@seucanal" },
      { p: "branding.cta", l: "Chamada", t: "text", ph: "SEGUE PRA MAIS" },
      {
        p: "branding.cta_position",
        l: "Onde fica a chamada",
        t: "sel",
        opts: [["auto", "automático"], ["top", "em cima"], ["middle", "no meio"], ["bottom", "embaixo"]],
      },
      { p: "branding.end_card", l: "Frase grande no fim", t: "bool" },
      { p: "branding.end_card_text", l: "Frase do fim", t: "text", ph: "vazio usa a chamada" },
      { p: "branding.end_card_s", l: "Duração do fim", t: "num", min: 0, max: 5, step: 0.1, unit: "s" },
      { p: "branding.accent", l: "Cor de destaque", t: "color" },
      { p: "branding.logo", l: "Logo (caminho)", t: "text" },
      { p: "branding.logo_position", l: "Posição do logo", t: "sel", opts: CORNERS },
      { p: "branding.logo_width", l: "Largura do logo", t: "num", min: 60, max: 600, unit: "px" },
    ],
  },
  {
    id: "publicacao",
    title: "Publicação",
    hint: "A nota vai de 0 a 10: 8 publica só clipe com nota 8 para cima.",
    fields: [
      { p: "publish.auto", l: "Publicar sozinho", t: "bool" },
      { p: "publish.auto_min_score", l: "Nota mínima para publicar", t: "num", min: 0, max: 10, step: 0.5 },
      {
        p: "publish.privacy",
        l: "Privacidade",
        t: "sel",
        opts: [["unlisted", "não listado"], ["public", "público"], ["private", "privado"]],
      },
      { p: "publish.schedule_hours", l: "Horários de postagem", t: "hours" },
      { p: "publish.max_attempts", l: "Tentativas em caso de erro", t: "num", min: 1, max: 20 },
      { p: "publish.retry_minutes", l: "Espera entre tentativas", t: "num", min: 1, max: 240, unit: "min" },
      { p: "publish.description_footer", l: "Rodapé da descrição", t: "text" },
    ],
  },
  {
    id: "custos",
    title: "Custos",
    fields: [
      { p: "pricing.daily_budget_usd", l: "Parar a triagem quando o dia passar de (0 desliga)", t: "num", min: 0, max: 1000, step: 0.5, unit: "US$" },
      { p: "pricing.max_candidates_per_hour", l: "Máximo de candidatos por hora (0 desliga)", t: "num", min: 0, max: 10000 },
      { p: "pricing.daily_alert_usd", l: "Avisar quando o dia passar de (0 desliga)", t: "num", min: 0, max: 1000, step: 0.5, unit: "US$" },
      { p: "pricing.brl_per_usd", l: "Cotação do dólar", t: "num", min: 0.1, max: 100, step: 0.01, unit: "R$" },
    ],
  },
  {
    id: "limpeza",
    title: "Limpeza",
    hint: "Só clipe publicado é apagado; o não publicado fica pelo prazo abaixo.",
    fields: [
      { p: "maintenance.enabled", l: "Limpeza automática", t: "bool" },
      { p: "maintenance.clip_retention_days", l: "Apagar clipe publicado depois de", t: "num", min: 1, max: 3650, unit: "dias" },
      { p: "maintenance.keep_unpublished_days", l: "Guardar não publicado por (0 = sempre)", t: "num", min: 0, max: 3650, unit: "dias" },
      { p: "maintenance.db_retention_days", l: "Apagar log e custo depois de", t: "num", min: 7, max: 3650, unit: "dias" },
      { p: "maintenance.run_every_hours", l: "Rodar a cada", t: "num", min: 1, max: 168, unit: "h" },
    ],
  },
  {
    id: "transcricao",
    title: "Transcrição",
    hint: "Trocar o modelo exige reiniciar o supervisor.",
    fields: [
      { p: "asr.keyterms", l: "Termos que a transcrição deve acertar", t: "list", ph: "nomes, gírias, separados por vírgula" },
      { p: "asr.models.openrouter", l: "Modelo via OpenRouter", t: "text" },
      { p: "asr.models.groq", l: "Modelo via Groq", t: "text" },
      { p: "asr.models.openai", l: "Modelo via OpenAI", t: "text" },
    ],
  },
];

function get(cfg: Config | undefined, path: string): unknown {
  return path.split(".").reduce<unknown>((o, k) => (o && typeof o === "object" ? (o as Config)[k] : undefined), cfg);
}

// {"a.b": 1} -> {a: {b: 1}}: o servidor mescla isso por cima do config.json
function nest(changes: Record<string, unknown>): Config {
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
const blank = (v: unknown) => (v == null ? "" : v);
const same = (a: unknown, b: unknown) => JSON.stringify(blank(a)) === JSON.stringify(blank(b));
const toHex = (v: unknown) => "#" + String(v || "0xFFD400").replace(/^0x/i, "").slice(-6);
const fromHex = (h: string) => "0x" + h.replace("#", "").toUpperCase();

function parseHours(raw: string): number[] {
  const hs = raw
    .split(/[,\s]+/)
    .map((x) => parseInt(x, 10))
    .filter((h) => Number.isInteger(h) && h >= 0 && h <= 23);
  return [...new Set(hs)].sort((a, b) => a - b);
}

const input =
  "w-full rounded-lg border border-line bg-bg px-3 py-2 outline-none focus:border-fg-subtle";

function Control({ f, value, onChange }: { f: Field; value: unknown; onChange: (v: unknown) => void }) {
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
          <span className="w-8 shrink-0 text-[12px] text-fg-subtle">{f.unit}</span>
        </div>
      );
    case "color":
      return (
        <div className="flex items-center gap-2">
          <input
            type="color"
            className="h-9 w-12 cursor-pointer rounded-lg border border-line bg-bg"
            value={toHex(value)}
            aria-label={f.l}
            onChange={(e) => onChange(fromHex(e.target.value))}
          />
          <span className="text-fg-muted tabular-nums">{toHex(value).toUpperCase()}</span>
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
function TextCommit({ value, ph, label, onCommit }: { value: string; ph?: string; label: string; onCommit: (v: string) => void }) {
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

export function Configuracoes() {
  const q = useConfig();
  const qc = useQueryClient();
  const [changes, setChanges] = useState<Record<string, unknown>>({});
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const cfg = q.data;

  const value = (p: string) => (p in changes ? changes[p] : get(cfg, p));
  const count = Object.keys(changes).length;
  const restart = useMemo(() => Object.keys(changes).some((p) => p.startsWith("asr.models")), [changes]);

  function set(p: string, v: unknown) {
    setMsg(null);
    setChanges((c) => {
      const next = { ...c };
      if (same(v, get(cfg, p))) delete next[p];
      else next[p] = v;
      return next;
    });
  }

  async function save() {
    setBusy(true);
    const r = await postJson("/api/config", nest(changes));
    setBusy(false);
    if (r.ok) {
      await qc.invalidateQueries({ queryKey: ["config"] });
      setChanges({});
      setMsg({ ok: true, text: restart ? "Salvo. Reinicie o supervisor para trocar o modelo." : "Salvo. Vale para os próximos clipes." });
    } else {
      setMsg({ ok: false, text: r.error || "Não deu para salvar." });
    }
  }

  return (
    <Page title="Configurações" sub="Valem para todas as lives. O que cada live tem de próprio fica no Ao vivo.">
      {!cfg ? (
        <Empty>{q.isError ? "Não deu para ler a configuração." : "Carregando…"}</Empty>
      ) : (
        <>
          <nav className="flex flex-wrap gap-1" aria-label="seções">
            {SECTIONS.map((s) => (
              <a
                key={s.id}
                href={`#/configuracoes`}
                onClick={(e) => {
                  e.preventDefault();
                  document.getElementById(`cfg-${s.id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
                }}
                className="rounded-lg bg-muted px-3 py-1.5 text-[12px] text-fg-muted hover:text-fg"
              >
                {s.title}
              </a>
            ))}
          </nav>
          <Card title="Chaves e contas">
            <p className="text-fg-muted">
              As chaves de API ficam no arquivo <code>.env</code> e não passam pelo painel. Endereços de LLM e as
              pastas de trabalho só mudam editando o <code>config.json</code>.
            </p>
          </Card>
          <div className="grid gap-4 lg:grid-cols-2">
            {SECTIONS.map((s) => (
              <div key={s.id} id={`cfg-${s.id}`} className="scroll-mt-4">
                <Card title={s.title}>
                  <div className="space-y-3">
                    {s.fields.map((f) => (
                      <label
                        key={f.p}
                        className={`grid items-center gap-x-4 gap-y-1.5 ${f.t === "bool" ? "grid-cols-[1fr_auto]" : "sm:grid-cols-[1fr_minmax(0,200px)]"}`}
                      >
                        <span className={f.p in changes ? "font-semibold" : ""}>
                          {f.l}
                          {f.p in changes && <span className="ml-1.5 inline-block size-1.5 rounded-full bg-accent align-middle" />}
                        </span>
                        <Control f={f} value={value(f.p)} onChange={(v) => set(f.p, v)} />
                      </label>
                    ))}
                  </div>
                  {s.hint && <p className="mt-4 text-[12px] text-fg-subtle">{s.hint}</p>}
                </Card>
              </div>
            ))}
          </div>
          <div className="h-16" />
          {(count > 0 || msg) && (
            <div className="sticky bottom-4 z-10 flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface px-4 py-3 shadow-lg">
              {count > 0 ? (
                <span>
                  {count} {count === 1 ? "mudança" : "mudanças"} sem salvar
                  {restart && <span className="ml-2 text-warn">o modelo de ASR pede reiniciar</span>}
                </span>
              ) : (
                <span className={msg?.ok ? "text-fg-muted" : "text-danger"}>{msg?.text}</span>
              )}
              {count > 0 && msg && !msg.ok && <span className="text-danger">{msg.text}</span>}
              <div className="ml-auto flex gap-2">
                {count > 0 && (
                  <>
                    <button
                      onClick={() => {
                        setChanges({});
                        setMsg(null);
                      }}
                      className="rounded-lg px-3 py-2 text-fg-muted hover:bg-muted"
                    >
                      Descartar
                    </button>
                    <button
                      onClick={save}
                      disabled={busy}
                      className="rounded-lg bg-accent px-4 py-2 font-semibold text-[#141414] disabled:opacity-60"
                    >
                      {busy ? "Salvando…" : "Salvar"}
                    </button>
                  </>
                )}
                {count === 0 && (
                  <button onClick={() => setMsg(null)} className="rounded-lg px-3 py-2 text-fg-muted hover:bg-muted" aria-label="fechar">
                    ×
                  </button>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </Page>
  );
}
