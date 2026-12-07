import { cn } from "cn";

export interface PageHeaderProps {
  title: string;
  description?: string;
  /** Ações alinhadas à direita do título. */
  children?: React.ReactNode;
  className?: string;
}

/**
 * Cabeçalho padrão das páginas da área autenticada: título, descrição
 * opcional e ações. O título é sempre um `h1` (um por página).
 */
export function PageHeader({
  title,
  description,
  children,
  className,
}: PageHeaderProps) {
  return (
    <div
      className={cn(
        "flex flex-wrap items-end justify-between gap-3",
        className,
      )}
    >
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {description !== undefined && description !== "" && (
          <p className="max-w-2xl text-sm text-muted-foreground">
            {description}
          </p>
        )}
      </div>
      {children !== undefined && <div className="flex items-center gap-2">{children}</div>}
    </div>
  );
}
