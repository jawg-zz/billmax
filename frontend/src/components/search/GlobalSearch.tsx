import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import type { KeyboardEvent as ReactKeyboardEvent } from "react"
import { useNavigate } from "react-router-dom"
import { useQuery } from "@tanstack/react-query"
import {
  ArrowDown,
  ArrowUp,
  CornerDownLeft,
  Loader2,
  Package,
  Radio,
  Receipt,
  Search,
  Ticket,
  Users,
  Wifi,
  type LucideIcon,
} from "lucide-react"
import { Dialog, DialogContent, DialogTitle } from "@/components/ui/dialog"
import { Input } from "@/components/ui/input"
import { cn } from "@/lib/utils"
import {
  globalSearch,
  type SearchResultItem,
  type SearchResults,
} from "@/services/search"

interface GlobalSearchProps {
  open: boolean
  onOpenChange: (open: boolean) => void
}

interface SearchGroup {
  key: keyof SearchResults
  label: string
  icon: LucideIcon
}

const searchGroups: SearchGroup[] = [
  { key: "customers", label: "Customers", icon: Users },
  { key: "invoices", label: "Invoices", icon: Receipt },
  { key: "subscriptions", label: "Subscriptions", icon: Wifi },
  { key: "cpe_devices", label: "CPE Devices", icon: Package },
  { key: "plans", label: "Plans", icon: Radio },
  { key: "tickets", label: "Tickets", icon: Ticket },
]

export function GlobalSearch({ open, onOpenChange }: GlobalSearchProps) {
  const navigate = useNavigate()
  const [query, setQuery] = useState("")
  const [debouncedQuery, setDebouncedQuery] = useState("")
  const [activeIndex, setActiveIndex] = useState(0)
  const listRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedQuery(query.trim())
    }, 200)
    return () => window.clearTimeout(timer)
  }, [query])

  useEffect(() => {
    if (!open) {
      setQuery("")
      setDebouncedQuery("")
      setActiveIndex(0)
    }
  }, [open])

  useEffect(() => {
    const handleShortcut = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault()
        onOpenChange(!open)
      }
    }
    document.addEventListener("keydown", handleShortcut)
    return () => document.removeEventListener("keydown", handleShortcut)
  }, [onOpenChange, open])

  const { data, isFetching } = useQuery({
    queryKey: ["global-search", debouncedQuery],
    queryFn: () => globalSearch(debouncedQuery),
    enabled: open && debouncedQuery.length >= 2,
    staleTime: 30_000,
  })

  const groups = useMemo(() => {
    let index = 0
    return searchGroups
      .map((group) => {
        const items = (data?.[group.key] ?? []).map((item) => ({
          item,
          index: index++,
        }))
        return { ...group, items }
      })
      .filter((group) => group.items.length > 0)
  }, [data])

  const flatResults = useMemo(
    () => groups.flatMap((group) => group.items.map(({ item }) => item)),
    [groups],
  )

  useEffect(() => {
    setActiveIndex(0)
  }, [debouncedQuery, data])

  useEffect(() => {
    const active = listRef.current?.querySelector<HTMLElement>(
      `[data-index="${activeIndex}"]`,
    )
    active?.scrollIntoView({ block: "nearest" })
  }, [activeIndex])

  const selectResult = useCallback(
    (item: SearchResultItem) => {
      onOpenChange(false)
      navigate(item.path)
    },
    [navigate, onOpenChange],
  )

  const handleKeyDown = (event: ReactKeyboardEvent<HTMLInputElement>) => {
    if (event.key === "ArrowDown") {
      event.preventDefault()
      if (flatResults.length > 0) {
        setActiveIndex((current) => (current + 1) % flatResults.length)
      }
    } else if (event.key === "ArrowUp") {
      event.preventDefault()
      if (flatResults.length > 0) {
        setActiveIndex(
          (current) => (current - 1 + flatResults.length) % flatResults.length,
        )
      }
    } else if (event.key === "Enter") {
      event.preventDefault()
      const item = flatResults[activeIndex]
      if (item) selectResult(item)
    } else if (event.key === "Escape") {
      event.preventDefault()
      onOpenChange(false)
    }
  }

  const hasQuery = debouncedQuery.length >= 2
  const showEmpty = hasQuery && !isFetching && flatResults.length === 0

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="top-[15%] h-auto translate-y-0 gap-0 overflow-hidden p-0 sm:max-w-xl sm:rounded-xl">
        <DialogTitle className="sr-only">Global search</DialogTitle>
        <div className="flex items-center gap-2 border-b border-border px-3 pr-10">
          <Search className="h-4 w-4 shrink-0 text-muted-foreground" />
          <Input
            autoFocus
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={handleKeyDown}
            placeholder="Search customers, invoices, subscriptions..."
            className="h-11 border-0 bg-transparent px-0 shadow-none focus-visible:border-0 focus-visible:ring-0"
            aria-label="Search"
          />
          {isFetching && (
            <Loader2 className="h-4 w-4 shrink-0 animate-spin text-muted-foreground" />
          )}
          <kbd className="hidden shrink-0 rounded border border-border bg-muted px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground sm:inline-block">
            Esc
          </kbd>
        </div>

        <div ref={listRef} className="max-h-[60vh] overflow-y-auto p-2">
          {!hasQuery && (
            <div className="px-3 py-8 text-center text-sm text-muted-foreground">
              Type at least 2 characters to search across your organization.
            </div>
          )}

          {hasQuery && isFetching && !data && (
            <div className="px-3 py-8 text-center text-sm text-muted-foreground">
              Searching...
            </div>
          )}

          {showEmpty && (
            <div className="px-3 py-8 text-center text-sm text-muted-foreground">
              No results for “{debouncedQuery}”
            </div>
          )}

          {hasQuery &&
            groups.map((group) => {
              const Icon = group.icon
              return (
                <div key={group.key} className="mb-2 last:mb-0">
                  <p className="flex items-center gap-1.5 px-2 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-widest text-muted-foreground">
                    <Icon className="h-3 w-3" />
                    {group.label}
                  </p>
                  {group.items.map(({ item, index }) => (
                    <button
                      key={`${item.type}-${item.id}`}
                      type="button"
                      data-index={index}
                      onMouseEnter={() => setActiveIndex(index)}
                      onClick={() => selectResult(item)}
                      className={cn(
                        "flex w-full items-center justify-between gap-3 rounded-lg px-2.5 py-2 text-left transition-colors",
                        index === activeIndex
                          ? "bg-accent text-accent-foreground"
                          : "text-foreground hover:bg-accent/60",
                      )}
                    >
                      <span className="min-w-0">
                        <span className="block truncate text-sm font-medium">
                          {item.title}
                        </span>
                        {item.subtitle && (
                          <span className="block truncate text-xs text-muted-foreground">
                            {item.subtitle}
                          </span>
                        )}
                      </span>
                      {index === activeIndex && (
                        <CornerDownLeft className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                      )}
                    </button>
                  ))}
                </div>
              )
            })}
        </div>

        <div className="flex items-center justify-between border-t border-border px-3 py-2 text-[10px] text-muted-foreground">
          <div className="flex items-center gap-3">
            <span className="flex items-center gap-1">
              <ArrowUp className="h-3 w-3" />
              <ArrowDown className="h-3 w-3" />
              Navigate
            </span>
            <span className="flex items-center gap-1">
              <CornerDownLeft className="h-3 w-3" />
              Open
            </span>
          </div>
          <span className="hidden sm:inline">Cmd/Ctrl+K to toggle</span>
        </div>
      </DialogContent>
    </Dialog>
  )
}
