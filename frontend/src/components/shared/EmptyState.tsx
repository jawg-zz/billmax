import type { ReactNode } from "react"
import { cn } from "@/lib/utils"
import { Inbox, Plus } from "lucide-react"
import { Button } from "@/components/ui/button"

interface EmptyStateProps {
  icon?: ReactNode
  title: string
  description?: string
  hint?: string
  action?: {
    label: string
    onClick: () => void
  }
  className?: string
}

export function EmptyState({
  icon,
  title,
  description,
  hint,
  action,
  className,
}: EmptyStateProps) {
  const message = description ?? hint

  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center gap-4 px-4 py-12 sm:py-16 text-center",
        "rounded-xl border border-dashed border-border bg-muted/30",
        className,
      )}
    >
      <div className="text-muted-foreground/70">
        {icon ?? <Inbox className="h-10 w-10" />}
      </div>
      <div className="space-y-1">
        <h3 className="text-base font-semibold text-foreground">{title}</h3>
        {message && (
          <p className="mx-auto max-w-sm text-sm text-muted-foreground">{message}</p>
        )}
      </div>
      {action && (
        <Button onClick={action.onClick}>
          <Plus className="h-4 w-4 mr-2" />
          {action.label}
        </Button>
      )}
    </div>
  )
}
