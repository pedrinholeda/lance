import { useState } from "react";
import { postJson } from "./api";

type Acc = { id: string; name: string; handle: string; has_avatar: boolean };

// identidade da conta na tela final de cada clipe: foto, nome e @
export function Identity({ acc, onSaved }: { acc: Acc; onSaved: () => void }) {
  const [name, setName] = useState(acc.name === acc.id ? "" : acc.name);
  const [handle, setHandle] = useState(acc.handle);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [ver, setVer] = useState(0);

  async function save() {
    setBusy(true);
    const r = await postJson("/api/accounts", { id: acc.id, name, handle });
    setBusy(false);
    setMsg(r.ok ? { ok: true, text: "salvo: vale para os próximos clipes" } : { ok: false, text: r.error || "falhou" });
    if (r.ok) onSaved();
  }

  async function upload(file: File) {
    if (file.size > 3 * 1024 * 1024) return setMsg({ ok: false, text: "foto grande demais (até 3 MB)" });
    setBusy(true);
    const data = await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result));
      reader.onerror = () => reject(reader.error);
      reader.readAsDataURL(file);
    });
    const r = await postJson(`/api/accounts/${acc.id}/avatar`, { data });
    setBusy(false);
    setMsg(r.ok ? { ok: true, text: "foto salva" } : { ok: false, text: r.error || "falhou" });
    if (r.ok) {
      setVer((v) => v + 1);
      onSaved();
    }
  }

  const field = "rounded-lg border border-line bg-bg px-3 py-1.5 text-footnote";
  return (
    <div className="flex w-full flex-wrap items-center gap-3 rounded-lg bg-muted p-3">
      <label className="relative size-16 shrink-0 cursor-pointer overflow-hidden rounded-full bg-bg ring-2 ring-white" title="trocar a foto">
        {acc.has_avatar || ver > 0 ? (
          <img src={`/api/accounts/${acc.id}/avatar.png?v=${ver}`} alt={`foto de ${acc.id}`} className="size-full object-cover" />
        ) : (
          <span className="flex size-full items-center justify-center text-caption text-fg-subtle">+ foto</span>
        )}
        <input
          type="file"
          accept="image/png,image/jpeg,image/webp"
          className="sr-only"
          aria-label={`foto de perfil de ${acc.id}`}
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) upload(f);
            e.target.value = "";
          }}
        />
      </label>
      <input value={name} onChange={(e) => setName(e.target.value)} placeholder="nome na tela final" maxLength={60} aria-label="nome" className={field} />
      <input value={handle} onChange={(e) => setHandle(e.target.value)} placeholder="@ do canal" maxLength={31} aria-label="@ do canal" className={field} />
      <button onClick={save} disabled={busy} className="rounded-lg border border-line px-3 py-1.5 text-footnote font-semibold disabled:opacity-50">
        salvar
      </button>
      {msg && <span className={`text-footnote ${msg.ok ? "text-fg-muted" : "text-danger"}`}>{msg.text}</span>}
      <p className="w-full text-caption text-fg-subtle">
        Aparecem na tela final dos clipes das lives desta conta: foto redonda, nome e @. Vazio usa o @ de Estilo do vídeo → Marca.
      </p>
    </div>
  );
}
