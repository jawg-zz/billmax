import { useAuth } from "@/contexts/AuthContext"
import { Button } from "@/components/ui/button"
import { ThemeToggle } from "@/components/ui/ThemeProvider"
import { MobileMenuButton } from "@/components/layout/Sidebar"
import { LogOut, Search } from "lucide-react"

export function Header({ onSearchClick }: { onSearchClick?: () => void }) {
  const { user, logout } = useAuth()

  return (
    <header className="h-14 border-b border-border bg-card/80 backdrop-blur-md flex items-center justify-between px-3 sm:px-4 lg:px-6 gap-2 sticky top-0 z-20">
      <div className="flex items-center gap-2 sm:gap-3 min-w-0">
        <MobileMenuButton className="md:hidden shrink-0" />
        <div className="hidden md:flex items-center gap-1.5 text-sm text-muted-foreground">
          <span className="text-foreground font-medium">Dashboard</span>
        </div>
        <button
          type="button"
          onClick={onSearchClick}
          className="flex items-center gap-2 rounded-lg border border-border bg-background/60 px-2.5 py-1.5 text-xs text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground"
          aria-label="Open global search"
        >
          <Search className="h-3.5 w-3.5" />
          <span className="hidden sm:inline">Search...</span>
          <kbd className="hidden items-center gap-0.5 rounded border border-border bg-muted px-1 py-0.5 text-[10px] font-medium sm:flex">
            <span className="text-[11px]">⌘</span>K
          </kbd>
        </button>
      </div>
      <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
        {user && (
          <div className="flex items-center gap-2 mr-1 sm:mr-2 min-w-0">
            <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary/10 text-[10px] font-bold text-primary">
              {user.email?.charAt(0).toUpperCase()}
            </div>
            <div className="hidden sm:block text-right min-w-0">
              <p className="text-xs font-medium leading-tight truncate max-w-[180px]">{user.email}</p>
              <p className="text-[10px] text-muted-foreground capitalize leading-tight">{user.role}</p>
            </div>
          </div>
        )}
        <ThemeToggle />
        <Button variant="ghost" size="sm" onClick={logout} className="text-muted-foreground hover:text-destructive hover:bg-destructive/5">
          <LogOut className="h-4 w-4 sm:mr-1.5" />
          <span className="hidden sm:inline">Logout</span>
        </Button>
      </div>
    </header>
  )
}
