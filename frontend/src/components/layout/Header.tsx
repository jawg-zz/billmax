import { useLocation } from "react-router-dom"
import { useAuth } from "@/contexts/AuthContext"
import { Button } from "@/components/ui/button"
import { ThemeToggle } from "@/components/ui/ThemeProvider"
import { MobileMenuButton } from "@/components/layout/Sidebar"
import { cn } from "@/lib/utils"
import { getUserDisplayName, getUserInitials, formatRole } from "@/lib/user"
import { LogOut, Search } from "lucide-react"

const ROUTE_LABELS: Record<string, string> = {
  customers: "Customers",
  plans: "Plans",
  subscriptions: "Subscriptions",
  usage: "Usage",
  inventory: "Inventory",
  invoices: "Invoices",
  mpesa: "M-Pesa",
  hotspot: "Hotspot",
  vouchers: "Vouchers",
  network: "Network",
  routers: "Routers",
  ipam: "IP Management",
  tickets: "Tickets",
  reports: "Reports",
  users: "Users",
  settings: "Settings",
}

const DETAIL_LABELS: Record<string, string> = {
  customers: "Customer",
  subscriptions: "Subscription",
  invoices: "Invoice",
  tickets: "Ticket",
}

function getBreadcrumbs(pathname: string): string[] {
  const segments = pathname.split("/").filter(Boolean)
  if (segments.length === 0) return ["Dashboard"]

  const crumbs: string[] = []

  segments.forEach((segment, index) => {
    const previous = segments[index - 1]

    if (segment === "new") {
      crumbs.push(previous === "customers" ? "New Customer" : "New")
      return
    }
    if (segment === "edit") {
      crumbs.push("Edit")
      return
    }
    if (ROUTE_LABELS[segment]) {
      crumbs.push(ROUTE_LABELS[segment])
      return
    }

    crumbs.push(DETAIL_LABELS[previous] ?? "Details")
  })

  return crumbs.length > 0 ? crumbs : ["Dashboard"]
}

export function Header({ onSearchClick }: { onSearchClick?: () => void }) {
  const { user, logout } = useAuth()
  const { pathname } = useLocation()
  const breadcrumbs = getBreadcrumbs(pathname)
  const currentPage = breadcrumbs[breadcrumbs.length - 1]

  return (
    <header className="sticky top-0 z-20 flex h-header items-center gap-2 border-b border-border bg-card/80 px-3 backdrop-blur-md sm:gap-3 sm:px-4 lg:px-6">
      <MobileMenuButton className="shrink-0 md:hidden" />

      <nav aria-label="Breadcrumb" className="hidden min-w-0 flex-1 items-center sm:flex">
        <ol className="flex min-w-0 items-center gap-1.5 text-sm">
          {breadcrumbs.map((crumb, index) => {
            const isLast = index === breadcrumbs.length - 1
            return (
              <li key={`${crumb}-${index}`} className="flex min-w-0 items-center gap-1.5">
                {index > 0 && <span className="text-muted-foreground/50">/</span>}
                <span
                  className={cn(
                    "truncate",
                    isLast ? "font-medium text-foreground" : "text-muted-foreground",
                  )}
                >
                  {crumb}
                </span>
              </li>
            )
          })}
        </ol>
      </nav>
      <span className="min-w-0 flex-1 truncate text-sm font-medium text-foreground sm:hidden">
        {currentPage}
      </span>

      <button
        type="button"
        onClick={onSearchClick}
        className="flex shrink-0 items-center gap-2 rounded-lg border border-border bg-background/60 px-2.5 py-1.5 text-xs text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground"
        aria-label="Open global search"
      >
        <Search className="h-3.5 w-3.5" />
        <span className="hidden sm:inline">Search...</span>
        <kbd className="hidden items-center gap-0.5 rounded border border-border bg-muted px-1 py-0.5 text-[10px] font-medium sm:flex">
          <span className="text-[11px]">⌘</span>K
        </kbd>
      </button>

      <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
        {user && (
          <div className="mr-1 flex items-center gap-2 sm:mr-2">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary/10 text-[11px] font-semibold text-primary">
              {getUserInitials(user)}
            </div>
            <div className="hidden min-w-0 text-right sm:block">
              <p className="max-w-[160px] truncate text-xs font-medium leading-tight text-foreground">
                {getUserDisplayName(user)}
              </p>
              <p className="max-w-[160px] truncate text-[10px] leading-tight text-muted-foreground">
                {formatRole(user.role)}
              </p>
            </div>
          </div>
        )}
        <ThemeToggle />
        <Button
          variant="ghost"
          size="sm"
          onClick={logout}
          className="text-muted-foreground hover:bg-destructive/5 hover:text-destructive"
        >
          <LogOut className="h-4 w-4 sm:mr-1.5" />
          <span className="hidden sm:inline">Logout</span>
        </Button>
      </div>
    </header>
  )
}
