import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useMemo, useRef, useState } from "react";
import { postJson, useConfig, useLanceState } from "../api";
import type { Config } from "../api";
import { Control, CORNERS, get, nest, same } from "../fields";
import type { Field } from "../fields";
import { Card, Empty, Page } from "../ui";

// o que um template muda: so render e marca (o resto e do config inteiro)
const GROUPS: { title: string; fields: Field[] }[] = [
  {
    title: "Layout",
    fields: [
      { p: "render.cam_layout", l: "Jogo + reação", t: "sel", opts: [["stack", "empilhado"], ["pip", "webcam no canto"]] },
      { p: "render.stack_split", l: "Empilhado: altura da webcam", t: "num", min: 0.25, max: 0.6, step: 0.01 },
      { p: "render.cam_switch", l: "Trocar câmera no meio (reação na webcam, zoom no lance)", t: "bool" },
      { p: "render.mode", l: "Sem webcam", t: "sel", opts: [["pad_blur", "barras com desfoque"], ["crop", "corte que segue a ação"]] },
      { p: "render.blur_sigma", l: "Desfoque do fundo", t: "num", min: 0, max: 60 },
      { p: "render.pip_scale", l: "Webcam no canto: tamanho", t: "num", min: 0.15, max: 0.6, step: 0.01 },
      { p: "render.pip_position", l: "Webcam no canto: posição", t: "sel", opts: CORNERS },
    ],
  },
  {
    title: "Fonte",
    fields: [
      {
        p: "render.font",
        l: "Fonte dos textos",
        t: "sel",
        opts: [
          ["Arial Black", "Arial Black (padrão)"],
          ["Anton", "Anton (alta e estreita)"],
          ["Archivo Black", "Archivo Black (larga)"],
          ["Bebas Neue", "Bebas Neue (fina, maiúsculas)"],
          ["Bangers", "Bangers (quadrinho)"],
        ],
      },
    ],
  },
  {
    title: "Legenda",
    fields: [
      { p: "render.burn_subs", l: "Legenda no vídeo", t: "bool" },
      { p: "render.karaoke_style", l: "Estilo", t: "sel", opts: [["contorno", "contorno preto"], ["caixa", "tarja escura atrás"]] },
      { p: "render.karaoke_color", l: "Cor do texto", t: "color", ass: true, fallback: "#FFFFFF" },
      { p: "render.karaoke_accent", l: "Cor da palavra falada", t: "color", ass: true, fallback: "#FFFF00" },
      { p: "render.karaoke_size", l: "Tamanho", t: "num", min: 40, max: 140 },
      { p: "render.karaoke_words", l: "Palavras por vez", t: "num", min: 1, max: 6 },
      { p: "render.karaoke_margin_v", l: "Distância do fundo", t: "num", min: 40, max: 700, unit: "px" },
      { p: "render.caption_censor", l: "Censurar palavrão na legenda", t: "bool" },
      {
        p: "render.audio_censor",
        l: "Palavrão no áudio",
        t: "sel",
        opts: [
          ["distorcao", "distorção leve na voz"],
          ["bipe", "bipe"],
          ["mudo", "silêncio"],
          ["off", "deixar como foi falado"],
        ],
      },
      { p: "render.garbled_caption", l: "Fala embolada vira piada (árabe ou ???)", t: "bool" },
      { p: "render.progress_bar", l: "Barra de progresso", t: "bool" },
    ],
  },
  {
    title: "Gancho",
    fields: [
      { p: "render.hook_caption", l: "Mostrar gancho", t: "bool" },
      {
        p: "render.hook_style",
        l: "Estilo",
        t: "sel",
        opts: [
          ["destaque", "destaque (2 linhas abaixo da webcam, jogo escurecido)"],
          ["classico", "clássico (texto no alto)"],
        ],
      },
      {
        p: "render.hook_font",
        l: "Fonte do destaque",
        t: "sel",
        opts: [
          ["Archivo Black", "Archivo Black (larga)"],
          ["Anton", "Anton (alta e estreita)"],
          ["Bebas Neue", "Bebas Neue (fina)"],
          ["Bangers", "Bangers (quadrinho)"],
        ],
      },
      { p: "render.hook_destaque_color", l: "Cor do destaque", t: "color", ass: true, fallback: "#FFC824" },
      { p: "render.hook_dim", l: "Escurecer o jogo (destaque)", t: "num", min: 0, max: 0.85, step: 0.05 },
      { p: "render.hook_position", l: "Posição", t: "sel", opts: [["top", "em cima"], ["middle", "no meio"], ["bottom", "embaixo"]] },
      { p: "render.hook_margin_v", l: "Distância da borda", t: "num", min: 20, max: 1700, step: 10, unit: "px" },
      { p: "render.hook_color", l: "Cor", t: "color", ass: true, fallback: "#FFFF00" },
      { p: "render.hook_size", l: "Tamanho", t: "num", min: 40, max: 160 },
      { p: "render.hook_s", l: "Tempo na tela", t: "num", min: 1, max: 15, step: 0.5, unit: "s" },
    ],
  },
  {
    title: "Marca",
    fields: [
      { p: "branding.handle", l: "@ do canal", t: "text", ph: "@seucanal" },
      {
        p: "branding.handle_style",
        l: "Como o @ aparece",
        t: "sel",
        opts: [
          ["faixa", "faixa (com tarja escura)"],
          ["marca", "marca d'água (translúcido, o clipe todo)"],
          ["logo", "nome do canal embaixo da imagem do canto"],
        ],
      },
      {
        p: "branding.watermark_position",
        l: "Marca d'água: onde",
        t: "sel",
        opts: [["centro", "no meio"], ["baixo", "um pouco abaixo do meio"], ["canto", "canto de baixo"]],
      },
      { p: "branding.watermark_opacity", l: "Marca d'água: opacidade", t: "num", min: 0.1, max: 0.8, step: 0.05 },
      { p: "branding.cta", l: "Chamada", t: "text", ph: "SEGUE PRA MAIS" },
      { p: "branding.cta_size", l: "Tamanho da chamada", t: "num", min: 24, max: 120 },
      { p: "branding.handle_size", l: "Tamanho do @", t: "num", min: 24, max: 120 },
      {
        p: "branding.cta_position",
        l: "Onde fica a chamada",
        t: "sel",
        opts: [["auto", "automático"], ["top", "em cima"], ["middle", "no meio"], ["bottom", "embaixo"]],
      },
      { p: "branding.end_card", l: "Frase grande no fim", t: "bool" },
      { p: "branding.end_card_text", l: "Frase do fim", t: "text", ph: "vazio usa a chamada" },
      { p: "branding.end_card_s", l: "Duração do fim", t: "num", min: 0, max: 5, step: 0.1, unit: "s" },
      {
        p: "branding.end_card_font",
        l: "Fonte da frase do fim",
        t: "sel",
        opts: [
          ["", "igual aos outros textos"],
          ["Anton", "Anton"],
          ["Archivo Black", "Archivo Black"],
          ["Bebas Neue", "Bebas Neue"],
          ["Bangers", "Bangers"],
        ],
      },
      { p: "branding.end_card_size", l: "Tamanho da frase do fim", t: "num", min: 40, max: 140 },
      { p: "branding.end_card_handle", l: "Mostrar o @ no fim", t: "bool" },
      { p: "branding.accent", l: "Cor de destaque", t: "color" },
      { p: "branding.credit", l: "Crédito do streamer (twitch.tv/canal)", t: "bool" },
      { p: "branding.credit_size", l: "Tamanho do crédito", t: "num", min: 20, max: 80 },
      { p: "branding.credit_offset", l: "Crédito: distância do fundo", t: "num", min: 0, max: 800, unit: "px" },
      {
        p: "branding.logo_position",
        l: "Posição do logo",
        t: "sel",
        opts: [...CORNERS, ["bc", "embaixo no centro"]],
      },
      { p: "branding.logo_width", l: "Largura do logo", t: "num", min: 60, max: 600, unit: "px" },
      { p: "branding.logo_opacity", l: "Opacidade do logo", t: "num", min: 0.1, max: 1, step: 0.05 },
      { p: "branding.logo_label_size", l: "Tamanho do nome embaixo do logo", t: "num", min: 20, max: 80 },
      {
        p: "branding.logo_label_font",
        l: "Fonte do nome embaixo do logo",
        t: "sel",
        opts: [
          ["", "igual aos outros textos"],
          ["Anton", "Anton"],
          ["Archivo Black", "Archivo Black"],
          ["Bebas Neue", "Bebas Neue"],
          ["Bangers", "Bangers"],
        ],
      },
    ],
  },
];
const PATHS = GROUPS.flatMap((g) => g.fields.map((f) => f.p));
const NAME = /^[a-z0-9][a-z0-9-]{0,31}$/;

export function Montagem() {
  const cfgQ = useConfig();
  const state = useLanceState();
  const qc = useQueryClient();
  const cfg = cfgQ.data;
  const templates = useMemo(() => (cfg?.templates as Record<string, Config>) || { default: {} }, [cfg]);
  const names = Object.keys(templates).sort((a, b) => (a === "default" ? -1 : b === "default" ? 1 : a.localeCompare(b)));
  const [tpl, setTpl] = useState("default");
  const [group, setGroup] = useState(GROUPS[0].title);
  const [edits, setEdits] = useState<Record<string, unknown>>({});
  const [hook, setHook] = useState("NÃO É POSSÍVEL");
  const [layout, setLayout] = useState("pip");
  const [img, setImg] = useState<string | null>(null);
  const [imgBusy, setImgBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [newName, setNewName] = useState("");
  const timer = useRef<number | undefined>(undefined);

  // valor do template: o que ele muda por cima do config; sem mudar, o do config
  const tplData = templates[tpl] || {};
  const saved = (p: string) => {
    const own = get(tplData, p);
    return own !== undefined ? own : get(cfg, p);
  };
  const value = (p: string) => (p in edits ? edits[p] : saved(p));
  const count = Object.keys(edits).length;

  useEffect(() => {
    setEdits({});
  }, [tpl]);

  // previa: um frame de clipe com o template, refeita meio segundo depois da ultima mudanca
  useEffect(() => {
    if (!cfg) return;
    window.clearTimeout(timer.current);
    timer.current = window.setTimeout(async () => {
      setImgBusy(true);
      const body: { template: string; hook: string; layout: string; render: Config; branding: Config } = {
        template: tpl,
        hook,
        layout,
        render: {},
        branding: {},
      };
      for (const p of PATHS) {
        const [sec, key] = p.split(".") as ["render" | "branding", string];
        const v = value(p);
        if (v !== undefined) body[sec][key] = v;
      }
      try {
        const r = await fetch("/api/preview", {
          method: "POST",
          credentials: "same-origin",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        });
        if (r.ok) {
          const url = URL.createObjectURL(await r.blob());
          setImg((old) => {
            if (old) URL.revokeObjectURL(old);
            return url;
          });
        }
      } finally {
        setImgBusy(false);
      }
    }, 500);
    return () => window.clearTimeout(timer.current);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cfg, tpl, edits, hook, layout]);

  function set(p: string, v: unknown) {
    setMsg(null);
    setEdits((e) => {
      const next = { ...e };
      if (same(v, saved(p))) delete next[p];
      else next[p] = v;
      return next;
    });
  }

  // o template guarda so o que difere do config: mudar o config depois ainda vale nele
  function diffFromBase(): { render: Config; branding: Config } {
    const changes: Record<string, unknown> = {};
    for (const p of PATHS) {
      const v = value(p);
      if (v !== undefined && !same(v, get(cfg, p))) changes[p] = v;
    }
    const nested = nest(changes);
    return { render: (nested.render as Config) || {}, branding: (nested.branding as Config) || {} };
  }

  async function save(name = tpl) {
    setBusy(true);
    const r = await postJson(`/api/templates/${encodeURIComponent(name)}`, { ...diffFromBase(), replace: true });
    setBusy(false);
    if (!r.ok) return setMsg({ ok: false, text: r.error || "não deu para salvar" });
    await qc.invalidateQueries({ queryKey: ["config"] });
    setEdits({});
    if (name !== tpl) setTpl(name);
    setMsg({ ok: true, text: name !== tpl ? `template ${name} criado` : "salvo: vale para os próximos clipes" });
  }

  async function remove() {
    if (tpl === "default" || !window.confirm(`Apagar o template ${tpl}? As lives que usam ele voltam ao default.`)) return;
    setBusy(true);
    const r = await fetch(`/api/templates/${encodeURIComponent(tpl)}`, {
      method: "DELETE",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json" },
    });
    setBusy(false);
    if (!r.ok) return setMsg({ ok: false, text: "não deu para apagar" });
    await qc.invalidateQueries({ queryKey: ["config"] });
    setTpl("default");
  }

  async function apply(slug: string, name: string | null) {
    const r = await postJson(`/api/streams/${encodeURIComponent(slug)}/template`, { template: name });
    if (!r.ok) setMsg({ ok: false, text: r.error || "não deu para aplicar" });
    await qc.invalidateQueries({ queryKey: ["state"] });
  }

  const streams = (state.data?.streams || []).filter((s) => s.status === "active");
  const okName = NAME.test(newName) && !(newName in templates);

  return (
    <Page title="Estilo do vídeo" sub="A cara dos seus clipes. A prévia muda na hora e não gasta nada.">
      {!cfg ? (
        <Empty>{cfgQ.isError ? "Não deu para ler a configuração." : "Carregando…"}</Empty>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-2">
            {names.map((n) => (
              <button
                key={n}
                onClick={() => {
                  setTpl(n);
                  setMsg(null);
                }}
                className={`rounded-lg px-3 py-1.5 text-footnote ${n === tpl ? "bg-surface font-semibold ring-1 ring-line" : "bg-muted text-fg-muted"}`}
              >
                {n}
              </button>
            ))}
            <span className="ml-auto flex items-center gap-2">
              <input
                value={newName}
                onChange={(e) => setNewName(e.target.value.toLowerCase())}
                placeholder="novo-template"
                aria-label="nome do novo template"
                className="w-36 rounded-lg border border-line bg-bg px-2 py-1.5 text-footnote"
              />
              <button
                onClick={() => {
                  save(newName);
                  setNewName("");
                }}
                disabled={!okName || busy}
                title="cria a partir do que está na tela"
                aria-label="criar template"
                className="rounded-lg border border-line px-3 py-1.5 text-footnote disabled:opacity-40"
              >
                criar
              </button>
            </span>
          </div>

          <div className="grid gap-4 lg:grid-cols-[300px_1fr]">
            <div className="space-y-3">
              <div className="relative overflow-hidden rounded-xl bg-black">
                {img ? (
                  <img src={img} alt={`prévia do template ${tpl}`} className="block aspect-[9/16] w-full object-contain" />
                ) : (
                  <div className="flex aspect-[9/16] items-center justify-center text-fg-subtle">gerando prévia…</div>
                )}
                {imgBusy && img && (
                  <span className="absolute right-2 top-2 rounded bg-black/70 px-1.5 py-0.5 text-caption text-white">
                    atualizando…
                  </span>
                )}
              </div>
              <label className="block">
                <span className="text-footnote text-fg-muted">Gancho do exemplo</span>
                <input
                  value={hook}
                  onChange={(e) => setHook(e.target.value)}
                  maxLength={60}
                  className="mt-1 w-full rounded-lg border border-line bg-bg px-3 py-2"
                />
              </label>
              <div className="grid grid-cols-3 gap-1 rounded-lg bg-muted p-1">
                {(
                  [
                    ["pip", "jogo + reação"],
                    ["face", "rosto"],
                    ["game", "jogo"],
                  ] as [string, string][]
                ).map(([v, l]) => (
                  <button
                    key={v}
                    onClick={() => setLayout(v)}
                    className={`rounded-md py-1.5 text-footnote ${layout === v ? "bg-surface font-semibold" : "text-fg-muted"}`}
                  >
                    {l}
                  </button>
                ))}
              </div>
              <Card title="Lives">
                {streams.length === 0 ? (
                  <p className="text-fg-subtle">Nenhuma live ativa.</p>
                ) : (
                  <ul className="space-y-2">
                    {streams.map((s) => (
                      <li key={s.slug} className="flex items-center justify-between gap-2">
                        <span className="truncate">{s.slug}</span>
                        <select
                          value={s.template || "default"}
                          onChange={(e) => apply(s.slug, e.target.value === "default" ? null : e.target.value)}
                          aria-label={`template da live ${s.slug}`}
                          className="rounded-lg border border-line bg-bg px-2 py-1 text-footnote"
                        >
                          {names.map((n) => (
                            <option key={n} value={n}>
                              {n}
                            </option>
                          ))}
                        </select>
                      </li>
                    ))}
                  </ul>
                )}
              </Card>
            </div>

            <div className="space-y-4">
              <div role="tablist" aria-label="Partes do estilo" className="flex flex-wrap gap-1 rounded-xl bg-muted p-1">
                {GROUPS.map((g) => (
                  <button
                    key={g.title}
                    role="tab"
                    aria-selected={group === g.title}
                    onClick={() => setGroup(g.title)}
                    className={`flex-1 rounded-lg px-3 py-2 ${group === g.title ? "bg-surface font-semibold" : "text-fg-muted"}`}
                  >
                    {g.title}
                  </button>
                ))}
              </div>
              {GROUPS.filter((g) => g.title === group).map((g) => (
                <Card key={g.title} title={g.title}>
                  <div className="space-y-3">
                    {g.fields.map((f) => {
                      const own = get(tplData, f.p) !== undefined;
                      return (
                        <label
                          key={f.p}
                          className={`grid items-center gap-x-4 gap-y-1.5 ${f.t === "bool" ? "grid-cols-[1fr_auto]" : "sm:grid-cols-[1fr_minmax(0,200px)]"}`}
                        >
                          <span className={f.p in edits ? "font-semibold" : ""}>
                            {f.l}
                            {own && !(f.p in edits) && (
                              <span className="ml-1.5 text-caption text-fg-subtle" title="este template muda o valor do config">
                                do template
                              </span>
                            )}
                            {f.p in edits && <span className="ml-1.5 inline-block size-1.5 rounded-full bg-accent align-middle" />}
                          </span>
                          <Control f={f} value={value(f.p)} onChange={(v) => set(f.p, v)} />
                        </label>
                      );
                    })}
                  </div>
                </Card>
              ))}
              <p className="text-footnote text-fg-subtle">
                O template guarda só o que difere dos Ajustes. Campo sem "do template" segue o config.
              </p>
            </div>
          </div>

          {(count > 0 || msg || tpl !== "default") && (
            <div className="sticky bottom-4 z-10 flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface px-4 py-3 shadow-lg">
              <span className={msg && !msg.ok ? "text-danger" : "text-fg-muted"}>
                {count > 0 ? `${count} ${count === 1 ? "mudança" : "mudanças"} em ${tpl}` : msg?.text || `template ${tpl}`}
              </span>
              <div className="ml-auto flex gap-2">
                {tpl !== "default" && count === 0 && (
                  <button onClick={remove} disabled={busy} className="rounded-lg px-3 py-2 text-danger hover:bg-muted">
                    Apagar template
                  </button>
                )}
                {count > 0 && (
                  <>
                    <button onClick={() => setEdits({})} className="rounded-lg px-3 py-2 text-fg-muted hover:bg-muted">
                      Descartar
                    </button>
                    <button
                      onClick={() => save()}
                      disabled={busy}
                      className="rounded-lg bg-accent px-4 py-2 font-semibold text-[#141414] disabled:opacity-60"
                    >
                      {busy ? "Salvando…" : "Salvar"}
                    </button>
                  </>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </Page>
  );
}
