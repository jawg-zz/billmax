import { useMemo, useState } from "react"
import { useQueries, useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import {
  listIpPools, createIpPool, updateIpPool, deleteIpPool, getPoolUtilization,
  listPoolAssignments, allocateIp, releaseAssignment,
  type IpPool, type IpPoolCreate, type IpPoolUtilization, type IpAssignment,
} from "@/services/ipam"
import { listRouters } from "@/services/routers"
import { listCustomers } from "@/services/customers"
import { listSubscriptions } from "@/services/subscriptions"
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
import { Plus, Pencil, Trash2, Network, Layers, Unplug } from "lucide-react"

interface PoolFormState {
  name: string
  subnet: string
  range_start: string
  range_end: string
  router_id: string
  gateway: string
  dns_servers: string
  is_active: boolean
}

const emptyPoolForm = (): PoolFormState => ({
  name: "",
  subnet: "",
  range_start: "",
  range_end: "",
  router_id: "",
  gateway: "",
  dns_servers: "",
  is_active: true,
})

interface AllocateFormState {
  ip_address: string
  customer_id: string
  subscription_id: string
  mac_address: string
  description: string
  status: string
}

const emptyAllocateForm = (): AllocateFormState => ({
  ip_address: "",
  customer_id: "",
  subscription_id: "",
  mac_address: "",
  description: "",
  status: "allocated",
})

interface PoolFormErrors {
  name?: string
  subnet?: string
  range_start?: string
  range_end?: string
}

function UtilizationBar({ utilization }: { utilization?: IpPoolUtilization }) {
  if (!utilization) {
    return <div className="h-2 w-28 rounded-full bg-muted animate-pulse" />
  }
  const used = utilization.allocated_ips + utilization.reserved_ips
  const pct = Math.min(100, Math.max(0, utilization.utilization_percentage))
  const color = pct >= 90 ? "bg-destructive" : pct >= 70 ? "bg-warning" : "bg-success"
  return (
    <div className="w-32 min-w-[7rem]">
      <div className="flex items-center justify-between gap-2 text-xs mb-1">
        <span className="tabular-nums font-medium">{used}/{utilization.total_ips}</span>
        <span className="text-muted-foreground tabular-nums">{pct}%</span>
      </div>
      <div className="h-2 w-full rounded-full bg-muted overflow-hidden" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label={`${utilization.pool_name} utilization`}>
        <div className={`h-full rounded-full transition-all ${color}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  )
}

export function IpamPage() {
  const queryClient = useQueryClient()
  const { toast } = useToast()
  const [createOpen, setCreateOpen] = useState(false)
  const [editTarget, setEditTarget] = useState<IpPool | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<IpPool | null>(null)
  const [detailPool, setDetailPool] = useState<IpPool | null>(null)
  const [form, setForm] = useState<PoolFormState>(emptyPoolForm())
  const [errors, setErrors] = useState<PoolFormErrors>({})

  const { data: pools, isLoading } = useQuery({
    queryKey: ["ipam-pools"],
    queryFn: () => listIpPools(),
  })

  const { data: routers } = useQuery({
    queryKey: ["routers"],
    queryFn: () => listRouters(),
  })

  const poolList = useMemo(() => pools ?? [], [pools])

  const utilizationQueries = useQueries({
    queries: poolList.map((pool) => ({
      queryKey: ["ipam-utilization", pool.id],
      queryFn: () => getPoolUtilization(pool.id),
      staleTime: 30_000,
    })),
  })

  const utilizationByPool = useMemo(() => {
    const map = new Map<string, IpPoolUtilization>()
    poolList.forEach((pool, idx) => {
      const data = utilizationQueries[idx]?.data
      if (data) map.set(pool.id, data)
    })
    return map
  }, [poolList, utilizationQueries])

  const invalidatePools = () => {
    queryClient.invalidateQueries({ queryKey: ["ipam-pools"] })
    queryClient.invalidateQueries({ queryKey: ["ipam-utilization"] })
  }

  const validate = (): boolean => {
    const e: PoolFormErrors = {}
    if (!form.name.trim()) e.name = "Pool name is required"
    if (!form.subnet.trim()) e.subnet = "Subnet CIDR is required"
    if (!form.range_start.trim()) e.range_start = "Range start is required"
    if (!form.range_end.trim()) e.range_end = "Range end is required"
    setErrors(e)
    return Object.keys(e).length === 0
  }

  const buildPoolPayload = (): IpPoolCreate => ({
    name: form.name.trim(),
    subnet: form.subnet.trim(),
    range_start: form.range_start.trim(),
    range_end: form.range_end.trim(),
    router_id: form.router_id || null,
    gateway: form.gateway.trim() || undefined,
    dns_servers: form.dns_servers.trim() || undefined,
    is_active: form.is_active,
  })

  const createMut = useMutation({
    mutationFn: () => createIpPool(buildPoolPayload()),
    onSuccess: () => {
      invalidatePools()
      setCreateOpen(false)
      setForm(emptyPoolForm())
      setErrors({})
      toast("success", "IP pool created")
    },
    onError: (err: any) => toast("error", err?.response?.data?.detail || "Failed to create IP pool"),
  })

  const updateMut = useMutation({
    mutationFn: () => updateIpPool(editTarget!.id, buildPoolPayload()),
    onSuccess: () => {
      invalidatePools()
      setEditTarget(null)
      setForm(emptyPoolForm())
      setErrors({})
      toast("success", "IP pool updated")
    },
    onError: (err: any) => toast("error", err?.response?.data?.detail || "Failed to update IP pool"),
  })

  const deleteMut = useMutation({
    mutationFn: (id: string) => deleteIpPool(id),
    onSuccess: () => {
      invalidatePools()
      setDeleteTarget(null)
      toast("success", "IP pool deleted")
    },
    onError: (err: any) => toast("error", err?.response?.data?.detail || "Failed to delete IP pool"),
  })

  const openEdit = (pool: IpPool) => {
    setEditTarget(pool)
    setForm({
      name: pool.name,
      subnet: pool.subnet,
      range_start: pool.range_start,
      range_end: pool.range_end,
      router_id: pool.router_id ?? "",
      gateway: pool.gateway ?? "",
      dns_servers: pool.dns_servers ?? "",
      is_active: pool.is_active,
    })
    setErrors({})
  }

  const routerName = (id: string | null) =>
    id ? routers?.find((r) => r.id === id)?.name ?? "Unknown router" : "—"

  const routerOptions = (routers ?? []).map((r) => ({
    value: r.id,
    label: `${r.name} (${r.ip_address})`,
  }))

  const poolColumns: Column<IpPool>[] = [
    {
      key: "name",
      header: "Pool",
      sortable: true,
      cell: (p) => (
        <button
          className="text-left font-medium text-primary hover:underline"
          onClick={() => setDetailPool(p)}
        >
          {p.name}
        </button>
      ),
    },
    {
      key: "subnet",
      header: "Subnet",
      sortable: true,
      cell: (p) => <span className="font-mono text-xs">{p.subnet}</span>,
    },
    {
      key: "range",
      header: "Range",
      hideOnMobile: true,
      cell: (p) => <span className="font-mono text-xs">{p.range_start} – {p.range_end}</span>,
    },
    {
      key: "router",
      header: "Router",
      hideOnMobile: true,
      cell: (p) => routerName(p.router_id),
    },
    {
      key: "utilization",
      header: "Utilization",
      cell: (p) => <UtilizationBar utilization={utilizationByPool.get(p.id)} />,
    },
    {
      key: "is_active",
      header: "Status",
      sortable: true,
      sortValue: (p) => (p.is_active ? 1 : 0),
      cell: (p) => <StatusBadge status={p.is_active ? "active" : "inactive"} />,
    },
    {
      key: "actions",
      header: "",
      cell: (p) => (
        <div className="flex gap-1">
          <Button
            variant="ghost"
            size="icon"
            title="Manage assignments"
            aria-label={`Manage assignments for ${p.name}`}
            onClick={() => setDetailPool(p)}
          >
            <Layers className="h-4 w-4" />
          </Button>
          <Button variant="ghost" size="icon" title="Edit" aria-label={`Edit ${p.name}`} onClick={() => openEdit(p)}>
            <Pencil className="h-4 w-4" />
          </Button>
          <Button
            variant="ghost"
            size="icon"
            title="Delete"
            aria-label={`Delete ${p.name}`}
            onClick={() => setDeleteTarget(p)}
          >
            <Trash2 className="h-4 w-4 text-destructive" />
          </Button>
        </div>
      ),
    },
  ]

  const formContent = (
    <>
      <FormField label="Pool Name" error={errors.name} required>
        <Input
          value={form.name}
          onChange={(e) => { setForm({ ...form, name: e.target.value }); setErrors({ ...errors, name: undefined }) }}
          placeholder="e.g. Residential PPPoE"
        />
      </FormField>
      <FormField label="Subnet (CIDR)" error={errors.subnet} required>
        <Input
          value={form.subnet}
          onChange={(e) => { setForm({ ...form, subnet: e.target.value }); setErrors({ ...errors, subnet: undefined }) }}
          placeholder="e.g. 10.10.0.0/24"
        />
      </FormField>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <FormField label="Range Start" error={errors.range_start} required>
          <Input
            value={form.range_start}
            onChange={(e) => { setForm({ ...form, range_start: e.target.value }); setErrors({ ...errors, range_start: undefined }) }}
            placeholder="10.10.0.10"
          />
        </FormField>
        <FormField label="Range End" error={errors.range_end} required>
          <Input
            value={form.range_end}
            onChange={(e) => { setForm({ ...form, range_end: e.target.value }); setErrors({ ...errors, range_end: undefined }) }}
            placeholder="10.10.0.254"
          />
        </FormField>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <FormField label="Router">
          <Select
            options={routerOptions}
            placeholder="Unassigned"
            value={form.router_id}
            onChange={(e) => setForm({ ...form, router_id: e.target.value })}
          />
        </FormField>
        <FormField label="Gateway">
          <Input
            value={form.gateway}
            onChange={(e) => setForm({ ...form, gateway: e.target.value })}
            placeholder="e.g. 10.10.0.1"
          />
        </FormField>
      </div>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <FormField label="DNS Servers">
          <Input
            value={form.dns_servers}
            onChange={(e) => setForm({ ...form, dns_servers: e.target.value })}
            placeholder="e.g. 8.8.8.8, 1.1.1.1"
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
    </>
  )

  return (
    <PageTransition>
      <PageHeader
        title="IP Address Management"
        description={`${poolList.length} IP pools`}
        actions={
          <Dialog open={createOpen} onOpenChange={(o) => { setCreateOpen(o); if (!o) { setForm(emptyPoolForm()); setErrors({}) } }}>
            <DialogTrigger asChild>
              <Button><Plus className="h-4 w-4 mr-2" />New Pool</Button>
            </DialogTrigger>
            <DialogContent className="sm:max-w-lg max-h-[90vh] overflow-y-auto">
              <DialogHeader><DialogTitle>Create IP Pool</DialogTitle></DialogHeader>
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

      {!isLoading && poolList.length === 0 ? (
        <EmptyState
          icon={<Network className="h-12 w-12" />}
          title="No IP pools yet"
          description="Create an IP pool to allocate addresses to customers and subscriptions"
          action={{ label: "New Pool", onClick: () => setCreateOpen(true) }}
        />
      ) : (
        <DataTable columns={poolColumns} data={poolList} loading={isLoading} pageSize={15} minWidth="760px" />
      )}

      <Dialog
        open={!!editTarget}
        onOpenChange={(o) => { if (!o) { setEditTarget(null); setForm(emptyPoolForm()); setErrors({}) } }}
      >
        <DialogContent className="sm:max-w-lg max-h-[90vh] overflow-y-auto">
          <DialogHeader><DialogTitle>Edit Pool — {editTarget?.name}</DialogTitle></DialogHeader>
          <form onSubmit={(e) => { e.preventDefault(); if (validate()) updateMut.mutate() }} className="space-y-4">
            {formContent}
            <div className="flex flex-col-reverse sm:flex-row justify-end gap-2 pt-2">
              <Button type="button" variant="outline" onClick={() => { setEditTarget(null); setForm(emptyPoolForm()); setErrors({}) }}>Cancel</Button>
              <Button type="submit" disabled={updateMut.isPending}>Save Changes</Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>

      <Dialog open={!!deleteTarget} onOpenChange={(o) => { if (!o) setDeleteTarget(null) }}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader><DialogTitle>Delete IP Pool</DialogTitle></DialogHeader>
          <p className="text-sm text-muted-foreground">
            Are you sure you want to delete <span className="font-medium text-foreground">{deleteTarget?.name}</span>?
            All of its IP assignments will be removed. This action cannot be undone.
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

      <Dialog open={!!detailPool} onOpenChange={(o) => { if (!o) setDetailPool(null) }}>
        <DialogContent className="sm:max-w-3xl max-h-[90vh] overflow-y-auto">
          {detailPool && (
            <PoolDetail
              pool={detailPool}
              utilization={utilizationByPool.get(detailPool.id)}
              onInvalidate={invalidatePools}
            />
          )}
        </DialogContent>
      </Dialog>
    </PageTransition>
  )
}

function PoolDetail({
  pool,
  utilization,
  onInvalidate,
}: {
  pool: IpPool
  utilization?: IpPoolUtilization
  onInvalidate: () => void
}) {
  const queryClient = useQueryClient()
  const { toast } = useToast()
  const [showAllocate, setShowAllocate] = useState(false)
  const [allocateForm, setAllocateForm] = useState<AllocateFormState>(emptyAllocateForm())
  const [releaseTarget, setReleaseTarget] = useState<IpAssignment | null>(null)

  const { data: assignments, isLoading } = useQuery({
    queryKey: ["ipam-assignments", pool.id],
    queryFn: () => listPoolAssignments(pool.id),
  })

  const { data: customers } = useQuery({
    queryKey: ["customers"],
    queryFn: () => listCustomers(),
  })

  const { data: subscriptions } = useQuery({
    queryKey: ["subscriptions"],
    queryFn: () => listSubscriptions(),
  })

  const invalidate = () => {
    onInvalidate()
    queryClient.invalidateQueries({ queryKey: ["ipam-assignments", pool.id] })
    queryClient.invalidateQueries({ queryKey: ["subscriptions"] })
  }

  const allocateMut = useMutation({
    mutationFn: () => {
      const payload = {
        status: allocateForm.status,
        ...(allocateForm.ip_address.trim() ? { ip_address: allocateForm.ip_address.trim() } : {}),
        ...(allocateForm.customer_id ? { customer_id: allocateForm.customer_id } : {}),
        ...(allocateForm.subscription_id ? { subscription_id: allocateForm.subscription_id } : {}),
        ...(allocateForm.mac_address.trim() ? { mac_address: allocateForm.mac_address.trim() } : {}),
        ...(allocateForm.description.trim() ? { description: allocateForm.description.trim() } : {}),
      }
      return allocateIp(pool.id, payload)
    },
    onSuccess: (assignment) => {
      invalidate()
      setAllocateForm(emptyAllocateForm())
      setShowAllocate(false)
      toast("success", "IP allocated", `${assignment.ip_address} reserved for the selected customer`)
    },
    onError: (err: any) => toast("error", err?.response?.data?.detail || "Failed to allocate IP"),
  })

  const releaseMut = useMutation({
    mutationFn: (id: string) => releaseAssignment(id),
    onSuccess: (assignment) => {
      invalidate()
      setReleaseTarget(null)
      toast("success", "IP released", `${assignment.ip_address} is now free`)
    },
    onError: (err: any) => toast("error", err?.response?.data?.detail || "Failed to release IP"),
  })

  const customerOptions = (customers ?? []).map((c) => ({
    value: c.id,
    label: `${c.first_name} ${c.last_name} (${c.phone})`,
  }))

  const subscriptionOptions = (subscriptions ?? [])
    .filter((s) => !allocateForm.customer_id || s.customer_id === allocateForm.customer_id)
    .map((s) => ({ value: s.id, label: `${s.id.slice(0, 8)}… — ${s.status}` }))

  const customerName = (id: string | null) => {
    if (!id) return null
    const c = customers?.find((x) => x.id === id)
    return c ? `${c.first_name} ${c.last_name}` : "Unknown customer"
  }

  const assignmentColumns: Column<IpAssignment>[] = [
    {
      key: "ip_address",
      header: "IP Address",
      sortable: true,
      cell: (a) => <span className="font-mono text-xs font-medium">{a.ip_address}</span>,
    },
    {
      key: "status",
      header: "Status",
      sortable: true,
      cell: (a) => <StatusBadge status={a.status} />,
    },
    {
      key: "customer",
      header: "Customer",
      cell: (a) => customerName(a.customer_id) ?? <span className="text-muted-foreground">—</span>,
    },
    {
      key: "subscription",
      header: "Subscription",
      hideOnMobile: true,
      cell: (a) => a.subscription_id
        ? <span className="font-mono text-xs">{a.subscription_id.slice(0, 8)}…</span>
        : <span className="text-muted-foreground">—</span>,
    },
    {
      key: "mac_address",
      header: "MAC",
      hideOnMobile: true,
      cell: (a) => a.mac_address
        ? <span className="font-mono text-xs">{a.mac_address}</span>
        : <span className="text-muted-foreground">—</span>,
    },
    {
      key: "actions",
      header: "",
      cell: (a) => (
        <Button
          variant="ghost"
          size="icon"
          title="Release IP"
          aria-label={`Release ${a.ip_address}`}
          disabled={a.status === "free"}
          onClick={() => setReleaseTarget(a)}
        >
          <Unplug className="h-4 w-4 text-destructive" />
        </Button>
      ),
    },
  ]

  return (
    <>
      <DialogHeader>
        <DialogTitle>IP Pool — {pool.name}</DialogTitle>
      </DialogHeader>

      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div className="text-sm space-y-1">
          <p className="font-mono text-xs text-muted-foreground">{pool.subnet} · {pool.range_start} – {pool.range_end}</p>
          <div className="flex items-center gap-3">
            <UtilizationBar utilization={utilization} />
            {utilization && (
              <span className="text-xs text-muted-foreground">
                {utilization.free_ips} free
              </span>
            )}
          </div>
        </div>
        <Button onClick={() => setShowAllocate((v) => !v)} disabled={!pool.is_active}>
          <Plus className="h-4 w-4 mr-2" />Allocate IP
        </Button>
      </div>

      {showAllocate && (
        <form
          onSubmit={(e) => { e.preventDefault(); allocateMut.mutate() }}
          className="space-y-4 rounded-lg border p-4 bg-muted/20"
        >
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <FormField label="IP Address">
              <Input
                value={allocateForm.ip_address}
                onChange={(e) => setAllocateForm({ ...allocateForm, ip_address: e.target.value })}
                placeholder="Leave blank for next available"
              />
            </FormField>
            <FormField label="Status" required>
              <Select
                options={[{ value: "allocated", label: "Allocated" }, { value: "reserved", label: "Reserved" }]}
                value={allocateForm.status}
                onChange={(e) => setAllocateForm({ ...allocateForm, status: e.target.value })}
              />
            </FormField>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <FormField label="Customer">
              <Select
                options={customerOptions}
                placeholder="Select customer"
                value={allocateForm.customer_id}
                onChange={(e) => setAllocateForm({ ...allocateForm, customer_id: e.target.value, subscription_id: "" })}
              />
            </FormField>
            <FormField label="Subscription">
              <Select
                options={subscriptionOptions}
                placeholder={allocateForm.customer_id ? "Select subscription" : "Select a customer first"}
                value={allocateForm.subscription_id}
                onChange={(e) => setAllocateForm({ ...allocateForm, subscription_id: e.target.value })}
                disabled={!allocateForm.customer_id}
              />
            </FormField>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <FormField label="MAC Address">
              <Input
                value={allocateForm.mac_address}
                onChange={(e) => setAllocateForm({ ...allocateForm, mac_address: e.target.value })}
                placeholder="Optional"
              />
            </FormField>
            <FormField label="Description">
              <Input
                value={allocateForm.description}
                onChange={(e) => setAllocateForm({ ...allocateForm, description: e.target.value })}
                placeholder="Optional note"
              />
            </FormField>
          </div>
          <div className="flex flex-col-reverse sm:flex-row justify-end gap-2">
            <Button type="button" variant="outline" onClick={() => { setShowAllocate(false); setAllocateForm(emptyAllocateForm()) }}>
              Cancel
            </Button>
            <Button type="submit" disabled={allocateMut.isPending}>Allocate</Button>
          </div>
        </form>
      )}

      <div>
        <h3 className="text-sm font-semibold mb-2">Assignments</h3>
        <DataTable
          columns={assignmentColumns}
          data={assignments ?? []}
          loading={isLoading}
          pageSize={10}
          minWidth="640px"
          emptyMessage="No IP assignments in this pool yet"
        />
      </div>

      <Dialog open={!!releaseTarget} onOpenChange={(o) => { if (!o) setReleaseTarget(null) }}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader><DialogTitle>Release IP Address</DialogTitle></DialogHeader>
          <p className="text-sm text-muted-foreground">
            Release <span className="font-mono font-medium text-foreground">{releaseTarget?.ip_address}</span> back to the pool?
            Any subscription using this address will be unlinked.
          </p>
          <div className="flex flex-col-reverse sm:flex-row justify-end gap-2 pt-2">
            <Button type="button" variant="outline" onClick={() => setReleaseTarget(null)}>Cancel</Button>
            <Button
              type="button"
              variant="destructive"
              disabled={releaseMut.isPending}
              onClick={() => releaseTarget && releaseMut.mutate(releaseTarget.id)}
            >
              Release
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </>
  )
}
