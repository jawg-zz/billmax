import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  listRouters, createRouter, updateRouter, deleteRouter, testRouterConnection,
  type Router, type RouterCreate,
} from "@/services/routers"
import { PageHeader } from "@/components/shared/PageHeader"
import { PageTransition } from "@/components/shared/PageTransition"
import { DataTable, type Column } from "@/components/shared/DataTable"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Select } from "@/components/ui/select"
import { FormField } from "@/components/ui/FormField"
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { StatusBadge } from "@/components/shared/StatusBadge"
import { EmptyState } from "@/components/ui/EmptyState"
import { useToast } from "@/components/ui/Toaster"
import { Plus, Pencil, Trash2, Router as RouterIcon, PlugZap } from "lucide-react"

const ROUTER_TYPES = [
  { value: "mikrotik_routeros", label: "MikroTik RouterOS" },
  { value: "freeradius", label: "FreeRADIUS" },
  { value: "other", label: "Other" },
]

const routerTypeLabel = (type: string) =>
  ROUTER_TYPES.find((t) => t.value === type)?.label ?? type

interface RouterFormState {
  name: string
  ip_address: string
  api_port: number
  username: string
  password: string
  secret: string
  type: string
  location: string
  is_active: boolean
}

const emptyForm = (): RouterFormState => ({
  name: "",
  ip_address: "",
  api_port: 8728,
  username: "admin",
  password: "",
  secret: "",
  type: "mikrotik_routeros",
  location: "",
  is_active: true,
})

interface FormErrors {
  name?: string
  ip_address?: string
  api_port?: string
  username?: string
}

export function RoutersPage() {
  const queryClient = useQueryClient()
  const { toast } = useToast()
  const [createOpen, setCreateOpen] = useState(false)
  const [editTarget, setEditTarget] = useState<Router | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<Router | null>(null)
  const [form, setForm] = useState<RouterFormState>(emptyForm())
  const [errors, setErrors] = useState<FormErrors>({})

  const { data, isLoading } = useQuery({
    queryKey: ["routers"],
    queryFn: () => listRouters(),
  })

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ["routers"] })

  const validate = (): boolean => {
    const e: FormErrors = {}
    if (!form.name.trim()) e.name = "Router name is required"
    if (!form.ip_address.trim()) e.ip_address = "IP address or hostname is required"
    if (!form.username.trim()) e.username = "Username is required"
    if (!Number.isInteger(form.api_port) || form.api_port < 1 || form.api_port > 65535) {
      e.api_port = "Port must be between 1 and 65535"
    }
    setErrors(e)
    return Object.keys(e).length === 0
  }

  const buildCreatePayload = (): RouterCreate => ({
    name: form.name.trim(),
    ip_address: form.ip_address.trim(),
    api_port: form.api_port,
    username: form.username.trim(),
    type: form.type,
    location: form.location.trim() || undefined,
    secret: form.secret.trim() || undefined,
    is_active: form.is_active,
    ...(form.password ? { password: form.password } : {}),
  })

  const createMut = useMutation({
    mutationFn: () => createRouter(buildCreatePayload()),
    onSuccess: () => {
      invalidate()
      setCreateOpen(false)
      setForm(emptyForm())
      setErrors({})
      toast("success", "Router created")
    },
    onError: (err: any) => toast("error", err?.response?.data?.detail || "Failed to create router"),
  })

  const updateMut = useMutation({
    mutationFn: () => {
      const payload = buildCreatePayload()
      return updateRouter(editTarget!.id, {
        ...payload,
        ...(form.password ? {} : { password: undefined }),
      })
    },
    onSuccess: () => {
      invalidate()
      setEditTarget(null)
      setForm(emptyForm())
      setErrors({})
      toast("success", "Router updated")
    },
    onError: (err: any) => toast("error", err?.response?.data?.detail || "Failed to update router"),
  })

  const deleteMut = useMutation({
    mutationFn: (id: string) => deleteRouter(id),
    onSuccess: () => {
      invalidate()
      setDeleteTarget(null)
      toast("success", "Router deleted")
    },
    onError: (err: any) => toast("error", err?.response?.data?.detail || "Failed to delete router"),
  })

  const testMut = useMutation({
    mutationFn: async (router: Router) => {
      const started = performance.now()
      const result = await testRouterConnection(router.id)
      return { result, latency: Math.round(performance.now() - started) }
    },
    onSuccess: ({ result, latency }, router) => {
      const summary = `${result.message} (${latency} ms)`
      if (result.success) {
        toast("success", `Connection OK — ${router.name}`, summary)
      } else {
        toast("error", `Connection failed — ${router.name}`, summary)
      }
    },
    onError: (err: any) => {
      toast("error", "Connection test failed", err?.response?.data?.detail || "Could not reach the router")
    },
  })

  const openEdit = (router: Router) => {
    setEditTarget(router)
    setForm({
      name: router.name,
      ip_address: router.ip_address,
      api_port: router.api_port,
      username: router.username,
      password: "",
      secret: router.secret ?? "",
      type: router.type,
      location: router.location ?? "",
      is_active: router.is_active,
    })
    setErrors({})
  }

  const columns: Column<Router>[] = [
    {
      key: "name",
      header: "Name",
      sortable: true,
      cell: (r) => <span className="font-medium">{r.name}</span>,
    },
    {
      key: "ip_address",
      header: "IP Address",
      sortable: true,
      cell: (r) => <span className="font-mono text-xs">{r.ip_address}:{r.api_port}</span>,
    },
    {
      key: "type",
      header: "Type",
      sortable: true,
      hideOnMobile: true,
      cell: (r) => <span className="text-sm">{routerTypeLabel(r.type)}</span>,
    },
    {
      key: "location",
      header: "Location",
      sortable: true,
      hideOnMobile: true,
      cell: (r) => r.location || <span className="text-muted-foreground">—</span>,
    },
    {
      key: "is_active",
      header: "Status",
      sortable: true,
      sortValue: (r) => (r.is_active ? 1 : 0),
      cell: (r) => <StatusBadge status={r.is_active ? "active" : "inactive"} />,
    },
    {
      key: "actions",
      header: "",
      cell: (r) => (
        <div className="flex gap-1">
          <Button
            variant="ghost"
            size="icon"
            title="Test connection"
            aria-label={`Test connection to ${r.name}`}
            disabled={testMut.isPending && testMut.variables?.id === r.id}
            onClick={() => testMut.mutate(r)}
          >
            <PlugZap className={`h-4 w-4 ${testMut.isPending && testMut.variables?.id === r.id ? "animate-pulse text-primary" : ""}`} />
          </Button>
          <Button variant="ghost" size="icon" title="Edit" aria-label={`Edit ${r.name}`} onClick={() => openEdit(r)}>
            <Pencil className="h-4 w-4" />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            title="Delete"
            aria-label={`Delete ${r.name}`}
            onClick={() => setDeleteTarget(r)}
          >
            <Trash2 className="h-4 w-4 text-destructive" />
          </Button>
        </div>
      ),
    },
  ]

  const formContent = (
    <>
      <FormField label="Name" error={errors.name} required>
        <Input
          value={form.name}
          onChange={(e) => { setForm({ ...form, name: e.target.value }); setErrors({ ...errors, name: undefined }) }}
          placeholder="e.g. Core Router — Nairobi"
        />
      </FormField>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <div className="sm:col-span-2">
          <FormField label="IP Address / Host" error={errors.ip_address} required>
            <Input
              value={form.ip_address}
              onChange={(e) => { setForm({ ...form, ip_address: e.target.value }); setErrors({ ...errors, ip_address: undefined }) }}
              placeholder="192.168.88.1"
            />
          </FormField>
        </div>
        <FormField label="API Port" error={errors.api_port} required>
          <Input
            type="number"
            value={form.api_port}
            onChange={(e) => { setForm({ ...form, api_port: +e.target.value }); setErrors({ ...errors, api_port: undefined }) }}
            min={1}
            max={65535}
          />
        </FormField>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <FormField label="Username" error={errors.username} required>
          <Input
            value={form.username}
            onChange={(e) => { setForm({ ...form, username: e.target.value }); setErrors({ ...errors, username: undefined }) }}
            autoComplete="off"
          />
        </FormField>
        <FormField label="Password">
          <Input
            type="password"
            value={form.password}
            onChange={(e) => setForm({ ...form, password: e.target.value })}
            placeholder={editTarget ? "Leave blank to keep current" : "Optional"}
            autoComplete="new-password"
          />
        </FormField>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <FormField label="Type" required>
          <Select
            options={ROUTER_TYPES}
            value={form.type}
            onChange={(e) => setForm({ ...form, type: e.target.value })}
          />
        </FormField>
        <FormField label="Status" required>
          <Select
            options={[{ value: "true", label: "Active" }, { value: "false", label: "Inactive" }]}
            value={form.is_active ? "true" : "false"}
            onChange={(e) => setForm({ ...form, is_active: e.target.value === "true" })}
          />
        </FormField>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <FormField label="Location">
          <Input
            value={form.location}
            onChange={(e) => setForm({ ...form, location: e.target.value })}
            placeholder="e.g. Westlands POP"
          />
        </FormField>
        <FormField label="API Secret">
          <Input
            value={form.secret}
            onChange={(e) => setForm({ ...form, secret: e.target.value })}
            placeholder="Optional"
          />
        </FormField>
      </div>
    </>
  )

  return (
    <PageTransition>
      <PageHeader
        title="Routers"
        description={`${data?.length ?? 0} network routers`}
        actions={
          <Dialog open={createOpen} onOpenChange={(o) => { setCreateOpen(o); if (!o) { setForm(emptyForm()); setErrors({}) } }}>
            <DialogTrigger asChild>
              <Button><Plus className="h-4 w-4 mr-2" />New Router</Button>
            </DialogTrigger>
            <DialogContent className="sm:max-w-lg max-h-[90vh] overflow-y-auto">
              <DialogHeader><DialogTitle>Add Router</DialogTitle></DialogHeader>
              <form onSubmit={(e) => { e.preventDefault(); if (validate()) createMut.mutate() }} className="space-y-4">
                {formContent}
                <div className="flex flex-col-reverse sm:flex-row justify-end gap-2 pt-2">
                  <Button type="button" variant="outline" onClick={() => setCreateOpen(false)}>Cancel</Button>
                  <Button type="submit" disabled={createMut.isPending}>Create</Button>
                </div>
              </form>
            </DialogContent>
          </Dialog>
        }
      />

      {!isLoading && (data ?? []).length === 0 ? (
        <EmptyState
          icon={<RouterIcon className="h-12 w-12" />}
          title="No routers yet"
          description="Add your first network router to manage connections and IP pools"
          action={{ label: "New Router", onClick: () => setCreateOpen(true) }}
        />
      ) : (
        <DataTable columns={columns} data={data ?? []} loading={isLoading} pageSize={15} minWidth="720px" />
      )}

      <Dialog
        open={!!editTarget}
        onOpenChange={(o) => { if (!o) { setEditTarget(null); setForm(emptyForm()); setErrors({}) } }}
      >
        <DialogContent className="sm:max-w-lg max-h-[90vh] overflow-y-auto">
          <DialogHeader><DialogTitle>Edit Router — {editTarget?.name}</DialogTitle></DialogHeader>
          <form onSubmit={(e) => { e.preventDefault(); if (validate()) updateMut.mutate() }} className="space-y-4">
            {formContent}
            <div className="flex flex-col-reverse sm:flex-row justify-end gap-2 pt-2">
              <Button type="button" variant="outline" onClick={() => { setEditTarget(null); setForm(emptyForm()); setErrors({}) }}>Cancel</Button>
              <Button type="submit" disabled={updateMut.isPending}>Save Changes</Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={!!deleteTarget} onOpenChange={(o) => { if (!o) setDeleteTarget(null) }}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader><DialogTitle>Delete Router</DialogTitle></DialogHeader>
          <p className="text-sm text-muted-foreground">
            Are you sure you want to delete <span className="font-medium text-foreground">{deleteTarget?.name}</span>?
            This action cannot be undone.
          </p>
          <div className="flex flex-col-reverse sm:flex-row justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setDeleteTarget(null)}>Cancel</Button>
            <Button
              type="button"
              variant="destructive"
              disabled={deleteMut.isPending}
              onClick={() => deleteTarget && deleteMut.mutate(deleteTarget.id)}
            >
              Delete
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </PageTransition>
  )
}
