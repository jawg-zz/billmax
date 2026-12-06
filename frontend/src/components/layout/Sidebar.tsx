import { useState } from "react"
import { createPortal } from "react-dom"
import { NavLink } from "react-router-dom"
import { cn } from "@/lib/utils"
import { getUserDisplayName, getUserInitials, formatRole } from "@/lib/user"
import { useAuth } from "@/contexts/AuthContext"
import {
  LayoutDashboard, Users, Radio, Receipt,
  Wifi, Phone, Ticket, Shield, BarChart3, Activity, Package,
  Menu, X, Settings, Router, Network, ChevronDown,
  type LucideIcon,
} from "lucide-react"

interface NavItem {
  to: string
  label: string
  icon: LucideIcon
  roles: string[]
}

interface NavGroup {
  label: string | null
  items: NavItem[]
}

const navGroups: NavGroup[] = [
  {
    label: null,
    items: [
      { to: "/", label: "Dashboard", icon: LayoutDashboard, roles: ["admin", "billing", "support", "tech"] },
    ],
  },
  {
    label: "Operations",
    items: [
      { to: "/customers", label: "Customers", icon: Users, roles: ["admin", "billing", "support", "tech"] },
      { to: "/plans", label: "Plans", icon: Radio, roles: ["admin", "billing"] },
      { to: "/subscriptions", label: "Subscriptions", icon: Wifi, roles: ["admin", "billing", "support", "tech"] },
      { to: "/usage", label: "Usage", icon: Activity, roles: ["admin", "billing", "tech"] },
      { to: "/inventory", label: "Inventory", icon: Package, roles: ["admin", "billing", "tech"] },
    ],
  },
  {
    label: "Billing",
    items: [
      { to: "/invoices", label: "Invoices", icon: Receipt, roles: ["admin", "billing"] },
      { to: "/mpesa", label: "M-Pesa", icon: Phone, roles: ["admin", "billing"] },
      { to: "/hotspot/vouchers", label: "Hotspot Vouchers", icon: Wifi, roles: ["admin", "billing"] },
    ],
  },
  {
    label: "Network",
    items: [
      { to: "/network/routers", label: "Routers", icon: Router, roles: ["admin", "billing", "tech"] },
      { to: "/network/ipam", label: "IP Management", icon: Network, roles: ["admin", "billing", "tech"] },
    ],
  },
  {
    label: "Support",
    items: [
      { to: "/tickets", label: "Tickets", icon: Ticket, roles: ["admin", "support"] },
    ],
  },
  {
    label: "Admin",
    items: [
      { to: "/reports", label: "Reports", icon: BarChart3, roles: ["admin", "billing"] },
      { to: "/users", label: "Users", icon: Shield, roles: ["admin"] },
      { to: "/settings", label: "Settings", icon: Settings, roles: ["admin"] },
    ],
  },
]

const COLLAPSED_STORAGE_KEY = "billmax-sidebar-collapsed-groups"

function readCollapsedGroups(): Record<string, boolean> {
  try {
    const raw = localStorage.getItem(COLLAPSED_STORAGE_KEY)
    if (!raw) return {}
    const parsed = JSON.parse(raw) as unknown
    return parsed && typeof parsed === "object" ? (parsed as Record<string, boolean>) : {}
  } catch {
    return {}
  }
}

function NavItemLink({ item, onNavigate }: { item: NavItem; onNavigate?: () => void }) {
  return (
    <NavLink
      to={item.to}
      end={item.to === "/"}
      onClick={onNavigate}
      className={({ isActive }) =>
        cn(
          "group flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition-colors",
          isActive
            ? "bg-primary/10 text-primary"
            : "text-muted-foreground hover:bg-accent hover:text-foreground",
        )
      }
    >
      <item.icon className="h-4 w-4 shrink-0" />
      <span className="truncate">{item.label}</span>
    </NavLink>
  )
}

function SidebarContent({ onNavigate, onClose }: { onNavigate?: () => void; onClose?: () => void }) {
  const { user } = useAuth()
  const [collapsedGroups, setCollapsedGroups] = useState<Record<string, boolean>>(readCollapsedGroups)

  const toggleGroup = (label: string) => {
    setCollapsedGroups((prev) => {
      const next = { ...prev, [label]: !prev[label] }
      try {
        localStorage.setItem(COLLAPSED_STORAGE_KEY, JSON.stringify(next))
      } catch {
        // Ignore storage failures (private mode, quota, etc.)
      }
      return next
    })
  }

  const visibleGroups = navGroups
    .map((group) => ({
      ...group,
      items: user
        ? group.items.filter((item) => user.is_superuser || item.roles.includes(user.role))
        : group.items,
    }))
    .filter((group) => group.items.length > 0)

  return (
    <>
      <div className="flex h-header items-center gap-3 border-b border-border px-5">
        <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground">
          <Wifi className="h-5 w-5" />
        </div>
        <div className="min-w-0 flex-1">
          <h1 className="truncate text-sm font-semibold tracking-tight text-foreground">BillMax</h1>
          <p className="truncate text-[10px] font-medium uppercase tracking-wider text-muted-foreground">ISP Billing System</p>
        </div>
        {onClose && (
          <button
            type="button"
            className="rounded-lg p-1.5 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground"
            onClick={onClose}
            aria-label="Close menu"
          >
            <X className="h-5 w-5" />
          </button>
        )}
      </div>

      <nav className="flex-1 overflow-y-auto px-3 py-4 space-y-2 scrollbar-thin">
        {visibleGroups.map((group) => {
          if (!group.label) {
            return (
              <div key="primary" className="space-y-0.5">
                {group.items.map((item) => (
                  <NavItemLink key={item.to} item={item} onNavigate={onNavigate} />
                ))}
              </div>
            )
          }

          const isCollapsed = collapsedGroups[group.label] === true
          return (
            <div key={group.label}>
              <button
                type="button"
                onClick={() => toggleGroup(group.label!)}
                aria-expanded={!isCollapsed}
                className="flex w-full items-center justify-between rounded-md px-3 py-1.5 text-[10px] font-semibold uppercase tracking-wider text-muted-foreground transition-colors hover:text-foreground"
              >
                <span>{group.label}</span>
                <ChevronDown
                  className={cn(
                    "h-3.5 w-3.5 transition-transform duration-200",
                    isCollapsed && "-rotate-90",
                  )}
                />
              </button>
              {!isCollapsed && (
                <div className="mt-0.5 space-y-0.5">
                  {group.items.map((item) => (
                    <NavItemLink key={item.to} item={item} onNavigate={onNavigate} />
                  ))}
                </div>
              )}
            </div>
          )
        })}
      </nav>

      {user && (
        <div className="border-t border-border p-3">
          <div className="flex items-center gap-3 rounded-lg px-2 py-1.5">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-primary/10 text-xs font-semibold text-primary">
              {getUserInitials(user)}
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium text-foreground">{getUserDisplayName(user)}</p>
              <p className="truncate text-xs text-muted-foreground">{user.email}</p>
              <p className="truncate text-[10px] font-medium uppercase tracking-wider text-muted-foreground/80">
                {formatRole(user.role)}
              </p>
            </div>
          </div>
        </div>
      )}
    </>
  )
}

export function Sidebar() {
  return (
    <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-border bg-card md:flex">
      <SidebarContent />
    </aside>
  )
}

export function MobileMenuButton({ className }: { className?: string }) {
  const [open, setOpen] = useState(false)

  return (
    <>
      <button
        type="button"
        className={cn("rounded-lg p-2 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground", className)}
        onClick={() => setOpen(true)}
        aria-label="Open menu"
      >
        <Menu className="h-5 w-5" />
      </button>

      {open &&
        createPortal(
          <div className="fixed inset-0 z-50 md:hidden">
            <div
              className="fixed inset-0 bg-black/50"
              onClick={() => setOpen(false)}
            />

            <div className="fixed inset-y-0 left-0 flex w-72 max-w-[85vw] flex-col border-r border-border bg-card shadow-xl animate-in slide-in-from-left">
              <SidebarContent onNavigate={() => setOpen(false)} onClose={() => setOpen(false)} />
            </div>
          </div>,
          document.body,
        )}
    </>
  )
}
