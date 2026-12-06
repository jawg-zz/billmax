import type { ReactNode } from "react"
import { AlertCircle, CheckCircle2 } from "lucide-react"
import { Button } from "@/components/ui/button"
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"
import { cn } from "@/lib/utils"
import type { SaveStatus } from "./types"

interface SettingsSectionProps {
  title: string
  description?: string
  children: ReactNode
}

export function SettingsSection({ title, description, children }: SettingsSectionProps) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        {description && <CardDescription>{description}</CardDescription>}
      </CardHeader>
      <CardContent className="space-y-6">{children}</CardContent>
    </Card>
  )
}

interface SettingsGroupProps {
  title?: string
  description?: string
  children: ReactNode
}

export function SettingsGroup({ title, description, children }: SettingsGroupProps) {
  return (
    <section className="space-y-4">
      {(title || description) && (
        <div className="space-y-1">
          {title && <h4 className="text-sm font-semibold text-foreground">{title}</h4>}
          {description && <p className="text-xs text-muted-foreground">{description}</p>}
        </div>
      )}
      {children}
    </section>
  )
}

interface FormGridProps {
  children: ReactNode
  className?: string
}

export function FormGrid({ children, className }: FormGridProps) {
  return <div className={cn("grid gap-4 sm:grid-cols-2", className)}>{children}</div>
}

interface SaveBarProps {
  onSave: () => void
  isSaving: boolean
  status: SaveStatus | null
  label?: string
  disabled?: boolean
}

export function SaveBar({ onSave, isSaving, status, label = "Save changes", disabled }: SaveBarProps) {
  return (
    <div className="flex flex-col gap-3 border-t pt-4 sm:flex-row sm:items-center sm:justify-between">
      <div className="min-h-[1.25rem] text-sm">
        {status && (
          <p
            className={cn(
              "flex items-center gap-1.5",
              status.type === "success" ? "text-success" : "text-destructive",
            )}
          >
            {status.type === "success" ? (
              <CheckCircle2 className="h-4 w-4" />
            ) : (
              <AlertCircle className="h-4 w-4" />
            )}
            <span>{status.message}</span>
          </p>
        )}
      </div>
      <Button onClick={onSave} disabled={isSaving || disabled}>
        {isSaving ? "Saving..." : label}
      </Button>
    </div>
  )
}
