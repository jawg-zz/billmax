import { useState } from "react"
import { Outlet } from "react-router-dom"
import { Sidebar } from "./Sidebar"
import { Header } from "./Header"
import { GlobalSearch } from "@/components/search/GlobalSearch"

export function AppLayout() {
  const [searchOpen, setSearchOpen] = useState(false)

  return (
    <div className="min-h-screen flex bg-background">
      <Sidebar />
      <div className="flex-1 min-w-0 flex flex-col md:ml-64">
        <Header onSearchClick={() => setSearchOpen(true)} />
        <main className="flex-1 min-w-0 p-3 sm:p-4 md:p-6 overflow-auto">
          <Outlet />
        </main>
      </div>
      <GlobalSearch open={searchOpen} onOpenChange={setSearchOpen} />
    </div>
  )
}
