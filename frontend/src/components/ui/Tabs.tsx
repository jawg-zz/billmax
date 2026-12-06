import * as React from "react"
import { cn } from "@/lib/utils"

export interface TabItem {
  key: string
  label: string
  icon?: React.ReactNode
  count?: number
}

interface TabsProps {
  tabs: TabItem[]
  value: string
  onChange: (value: string) => void
  label: string
  idPrefix?: string
  className?: string
}

export function Tabs({
  tabs,
  value,
  onChange,
  label,
  idPrefix = "tab",
  className,
}: TabsProps) {
  const listRef = React.useRef<HTMLDivElement>(null)

  const handleKeyDown = (event: React.KeyboardEvent, index: number) => {
    if (
      event.key !== "ArrowRight" &&
      event.key !== "ArrowLeft" &&
      event.key !== "Home" &&
      event.key !== "End"
    ) {
      return
    }
    event.preventDefault()
    let next = index
    if (event.key === "ArrowRight") next = (index + 1) % tabs.length
    else if (event.key === "ArrowLeft") next = (index - 1 + tabs.length) % tabs.length
    else if (event.key === "Home") next = 0
    else if (event.key === "End") next = tabs.length - 1

    onChange(tabs[next].key)
    const buttons = listRef.current?.querySelectorAll<HTMLButtonElement>('[role="tab"]')
    buttons?.[next]?.focus()
  }

  return (
    <div className={cn("max-w-full overflow-x-auto border-b", className)}>
      <div
        ref={listRef}
        role="tablist"
        aria-label={label}
        className="flex min-w-max items-center gap-1"
      >
        {tabs.map((tab, index) => {
          const selected = tab.key === value
          return (
            <button
              key={tab.key}
              type="button"
              role="tab"
              id={`${idPrefix}-${tab.key}`}
              aria-selected={selected}
              aria-controls={`${idPrefix}-panel-${tab.key}`}
              tabIndex={selected ? 0 : -1}
              onClick={() => onChange(tab.key)}
              onKeyDown={(event) => handleKeyDown(event, index)}
              className={cn(
                "inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-t-md border-b-2 px-3 py-2 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring",
                selected
                  ? "border-primary text-foreground"
                  : "border-transparent text-muted-foreground hover:border-border hover:text-foreground",
              )}
            >
              {tab.icon}
              <span>{tab.label}</span>
              {tab.count != null && (
                <span className="inline-flex items-center rounded-full bg-muted px-1.5 py-0.5 text-[11px] font-medium text-muted-foreground">
                  {tab.count}
                </span>
              )}
            </button>
          )
        })}
      </div>
    </div>
  )
}

interface TabPanelProps {
  value: string
  active: string
  idPrefix?: string
  className?: string
  children: React.ReactNode
}

export function TabPanel({
  value,
  active,
  idPrefix = "tab",
  className,
  children,
}: TabPanelProps) {
  if (value !== active) return null
  return (
    <div
      role="tabpanel"
      id={`${idPrefix}-panel-${value}`}
      aria-labelledby={`${idPrefix}-${value}`}
      className={cn("pt-4 md:pt-6", className)}
    >
      {children}
    </div>
  )
}
