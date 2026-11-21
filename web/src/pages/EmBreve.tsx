import { Card, Page } from "../ui";

export function EmBreve({ title, what }: { title: string; what: string }) {
  return (
    <Page title={title}>
      <Card>
        <p className="text-fg-muted">{what}</p>
        <p className="mt-3">
          Por enquanto, use o{" "}
          <a href="/" className="font-semibold text-accent-text underline underline-offset-2">
            painel atual
          </a>
          : ele continua no ar até o novo fazer tudo o que ele faz.
        </p>
      </Card>
    </Page>
  );
}
