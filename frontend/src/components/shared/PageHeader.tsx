import type { ReactNode } from "react"

interface PageHeaderProps {
  title: string
  description?: string
  actions?: ReactNode
}

export function PageHeader({ title, description, actions }: PageHeaderProps) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-center justify-between mb-4 md:mb-6 gap-3">
      <div className="min-w-0">
        {title && <h1 className="text-xl md:text-2xl font-bold tracking-tight">{title}</h1>}
        {description && (
          <p className="text-sm text-muted-foreground mt-1">{description}</p>
        )}
      </div>
      {actions && <div className="flex w-full sm:w-auto items-center gap-2 flex-wrap">{actions}</div>}
    </div>
  )
}
