import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import { postJson } from "./api";
import type { Clip } from "./api";
import { Editor, Kbd, Parts, PostEditor } from "./ClipParts";
import { Score } from "./ui";

// uma secao que abre e fecha: so o que interessa aberto
function Section({
  title,
  summary,
  open,
  onToggle,
  children,
}: {
  title: string;
  summary: string;
  open: boolean;
  onToggle: () => void;
  children: ReactNode;
}) {
  return (
    <div className="border-t border-line first:border-t-0">
      <button onClick={onToggle} aria-expanded={open} className="flex w-full items-center gap-3 px-5 py-4 text-left">
        <span className="min-w-0 flex-1">
          <span className="block font-semibold">{title}</span>
          <span className="block truncate text-[13px] text-fg-subtle">{summary}</span>
        </span>
        <span className="text-fg-subtle" aria-hidden="true">
          {open ? "−" : "+"}
        </span>
      </button>
      {open && <div className="px-5 pb-5">{children}</div>}
    </div>
  );
}

// o clipe aberto: video, decisao e os ajustes em secoes
export function ClipView({
  clip,
  position,
  onClose,
  onPrev,
  onNext,
  onDecided,
}: {
  clip: Clip;
  position: string;
  onClose: () => void;
  onPrev?: () => void;
  onNext?: () => void;
  onDecided: (id: number) => void;
}) {
  const qc = useQueryClient();
  const video = useRef<HTMLVideoElement>(null);
  const [open, setOpen] = useState<string | null>("ajustes");
  const [msg, setMsg] = useState("");
  const refresh = () => {
    qc.invalidateQueries({ queryKey: ["clips"] });
    qc.invalidateQueries({ queryKey: ["state"] });
  };

  async function toggleFavorite() {
    await postJson("/api/clips/bulk", { ids: [clip.id], action: clip.favorite ? "unfavorite" : "favorite" });
    refresh();
  }

  async function decide(status: "approved" | "rejected") {
    const r = await postJson(`/api/clip/${clip.id}/review`, { status });
    if (!r.ok) return setMsg(r.error || "não deu para salvar");
    setMsg("");
    refresh();
    onDecided(clip.id);
  }

  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || e.ctrlKey || e.metaKey || e.altKey) return;
      const v = video.current;
      const key = e.key.toLowerCase();
      if (key === "a") decide("approved");
      else if (key === "r") decide("rejected");
      else if (key === "f") toggleFavorite();
      else if (key === "escape") onClose();
      else if (key === "arrowleft" && onPrev) onPrev();
      else if (key === "arrowright" && onNext) onNext();
      else if (v && key === "k") v.paused ? v.play() : v.pause();
      else if (v && key === "j") v.currentTime = Math.max(0, v.currentTime - 5);
      else if (v && key === "l") v.currentTime = Math.min(v.duration || 0, v.currentTime + 5);
      else return;
      e.preventDefault();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const toggle = (id: string) => setOpen(open === id ? null : id);
  const status =
    clip.review === "approved" ? "aprovado" : clip.review === "rejected" ? "rejeitado" : "esperando revisão";

  return (
    <div className="mx-auto w-full max-w-6xl space-y-5 px-4 py-6 pb-28 md:px-10 lg:pb-8">
      <div className="flex flex-wrap items-center gap-3">
        <button onClick={onClose} className="font-medium text-fg-muted hover:text-fg">
          ← Clipes
        </button>
        <span className="flex-1" />
        <span className="text-[13px] text-fg-subtle">{position}</span>
        <button
          onClick={onPrev}
          disabled={!onPrev}
          aria-label="Clipe anterior"
          className="size-9 rounded-lg border border-line bg-surface disabled:opacity-40"
        >
          ‹
        </button>
        <button
          onClick={onNext}
          disabled={!onNext}
          aria-label="Próximo clipe"
          className="size-9 rounded-lg border border-line bg-surface disabled:opacity-40"
        >
          ›
        </button>
      </div>

      <div className="grid gap-8 lg:grid-cols-[minmax(0,360px)_1fr]">
        <div className="space-y-2">
          <video
            key={clip.id}
            ref={video}
            src={clip.video_url || undefined}
            controls
            autoPlay
            playsInline
            className="mx-auto aspect-[9/16] max-h-[70vh] w-full rounded-2xl bg-black object-contain"
          />
          <p className="hidden text-center text-[12px] text-fg-subtle md:block">
            <Kbd>A</Kbd> aprova · <Kbd>R</Kbd> rejeita · <Kbd>J</Kbd> <Kbd>K</Kbd> <Kbd>L</Kbd> player · setas: outro
            clipe
          </p>
        </div>

        <div className="min-w-0 space-y-4">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2 text-[13px] text-fg-subtle">
              <Score value={clip.score} />
              {clip.slug} · {clip.duration ? `${Math.round(clip.duration)}s` : "—"} · {clip.when} · {status}
            </div>
            <div className="flex items-start gap-3">
              <h1 className="min-w-0 flex-1 text-[22px] font-bold tracking-tight">
                {clip.title || clip.hook || `clipe #${clip.id}`}
              </h1>
              <button
                onClick={toggleFavorite}
                aria-pressed={!!clip.favorite}
                className={`shrink-0 rounded-lg border px-3 py-1.5 font-semibold ${
                  clip.favorite ? "border-accent bg-accent text-[#141414]" : "border-line"
                }`}
              >
                {clip.favorite ? "★ Favorito" : "☆ Favoritar"}
              </button>
            </div>
            {clip.why && <p className="text-fg-muted">{clip.why}</p>}
          </div>

          <div className="fixed inset-x-0 bottom-0 z-10 grid grid-cols-4 gap-2 border-t border-line bg-bg p-3 lg:static lg:border-0 lg:bg-transparent lg:p-0">
            <button
              onClick={() => decide("rejected")}
              className="rounded-xl border border-line bg-surface py-3 font-semibold text-danger"
            >
              Rejeitar
            </button>
            <button
              onClick={() => decide("approved")}
              className="col-span-2 rounded-xl bg-accent py-3 font-bold text-[#141414]"
            >
              Aprovar
            </button>
            <a
              href={clip.video_url || undefined}
              download={`${clip.slug || "clipe"}-${clip.id}.mp4`}
              title="Baixar o vídeo (para postar à mão)"
              className="flex items-center justify-center rounded-xl border border-line bg-surface py-3 font-semibold"
            >
              Baixar
            </a>
          </div>
          {msg && <p className="text-danger">{msg}</p>}

          <div className="overflow-hidden rounded-2xl border border-line bg-surface">
            <Section
              title="Ajustes do vídeo"
              summary="gancho, frase do fim, corte, layout e câmera"
              open={open === "ajustes"}
              onToggle={() => toggle("ajustes")}
            >
              <Editor clip={clip} onSaved={refresh} />
            </Section>
            <Section
              title="Post no YouTube"
              summary="título, descrição e hashtags"
              open={open === "post"}
              onToggle={() => toggle("post")}
            >
              <PostEditor clip={clip} onSaved={refresh} />
            </Section>
            <Section
              title="Notas do juiz"
              summary="gancho, momento, visual, energia e ritmo"
              open={open === "notas"}
              onToggle={() => toggle("notas")}
            >
              <Parts parts={clip.parts} />
            </Section>
          </div>
          <p className="text-[12px] text-fg-subtle">
            Aprovar ou rejeitar conta como voto e ensina a nota mínima. Nada aqui gasta API; refazer o vídeo só usa
            este computador.
          </p>
        </div>
      </div>
    </div>
  );
}
