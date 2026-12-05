import { useMemo, useState, type ReactNode } from "react"
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query"
import {
  CreditCard,
  FileText,
  Loader2,
  MessageSquarePlus,
  RotateCcw,
  Smartphone,
  Wifi,
  Zap,
} from "lucide-react"
import type { Customer } from "@/services/customers"
import { listSubscriptions, type Subscription } from "@/services/subscriptions"
import {
  createInvoice,
  listInvoices,
  recordPayment,
  type Invoice,
} from "@/services/invoices"
import { listCpeDevices, type CpeDevice } from "@/services/inventory"
import { listPlans } from "@/services/plans"
import { initiateStkPush } from "@/services/mpesa"
import { pingCpe } from "@/services/diagnostics"
import { restore } from "@/services/provisioning"
import { createTicket } from "@/services/tickets"
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { Select } from "@/components/ui/select"
import { FormField } from "@/components/ui/FormField"
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog"
import { useToast } from "@/components/ui/Toaster"

type DialogKey = "stk" | "ping" | "reconnect" | "invoice" | "payment" | "ticket" | null

function formatDateInput(date: Date): string {
  const month = String(date.getMonth() + 1).padStart(2, "0")
  const day = String(date.getDate()).padStart(2, "0")
  return `${date.getFullYear()}-${month}-${day}`
}

function addDays(days: number): string {
  const date = new Date()
  date.setDate(date.getDate() + days)
  return formatDateInput(date)
}

function QuickActionButton({
  icon,
  label,
  onClick,
  disabled,
  hint,
}: {
  icon: ReactNode
  label: string
  onClick: () => void
  disabled?: boolean
  hint?: string
}) {
  return (
    <Button
      variant="outline"
      className="h-auto justify-start gap-2 whitespace-normal py-2.5 text-left"
      onClick={onClick}
      disabled={disabled}
      title={hint}
    >
      <span className="shrink-0 text-primary">{icon}</span>
      <span className="text-xs sm:text-sm font-medium">{label}</span>
    </Button>
  )
}

export function CustomerQuickActions({ customer }: { customer: Customer }) {
  const queryClient = useQueryClient()
  const { toast } = useToast()

  const [dialog, setDialog] = useState<DialogKey>(null)

  const { data: subscriptions } = useQuery({
    queryKey: ["subscriptions", "customer", customer.id],
    queryFn: () => listSubscriptions(),
    enabled: !!customer.id,
  })

  const { data: invoices } = useQuery({
    queryKey: ["invoices", "customer", customer.id],
    queryFn: () => listInvoices({ customer_id: customer.id }),
    enabled: !!customer.id,
  })

  const { data: cpeDevices } = useQuery({
    queryKey: ["cpe-devices", "customer", customer.id],
    queryFn: () => listCpeDevices({ customer_id: customer.id }),
    enabled: !!customer.id,
  })

  const { data: plans } = useQuery({
    queryKey: ["plans"],
    queryFn: () => listPlans(),
  })

  const customerSubs = useMemo(
    () => (subscriptions ?? []).filter((s) => s.customer_id === customer.id),
    [subscriptions, customer.id],
  )
  const suspendedSubs = customerSubs.filter((s) => s.status === "suspended")
  const unpaidInvoices = (invoices ?? []).filter(
    (i) => i.balance_due > 0 && i.status !== "paid",
  )
  const devices = cpeDevices ?? []
  const planMap = useMemo(
    () => new Map((plans ?? []).map((p) => [p.id, p])),
    [plans],
  )

  // ---- Send STK prompt ----
  const [stkAmount, setStkAmount] = useState("")
  const [stkPhone, setStkPhone] = useState("")
  const [stkInvoiceId, setStkInvoiceId] = useState("")

  const stkMut = useMutation({
    mutationFn: () =>
      initiateStkPush({
        customer_id: customer.id,
        amount: Number(stkAmount),
        phone: stkPhone,
        invoice_id: stkInvoiceId || undefined,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["mpesa", "customer", customer.id] })
      queryClient.invalidateQueries({ queryKey: ["invoices", "customer", customer.id] })
      toast("success", "STK prompt sent", "The customer will receive a payment request on their phone.")
      setDialog(null)
    },
    onError: (err: any) =>
      toast("error", err?.response?.data?.detail || "Failed to send STK prompt"),
  })

  const openStk = () => {
    const invoice = unpaidInvoices[0]
    setStkAmount(invoice ? String(invoice.balance_due) : "")
    setStkPhone(customer.mpesa_phone || customer.phone || "")
    setStkInvoiceId(invoice ? invoice.id : "")
    stkMut.reset()
    setDialog("stk")
  }

  // ---- Ping CPE ----
  const [pingDeviceId, setPingDeviceId] = useState("")

  const pingMut = useMutation({
    mutationFn: () => pingCpe(pingDeviceId),
    onSuccess: (result) => {
      queryClient.invalidateQueries({ queryKey: ["cpe-devices", "customer", customer.id] })
      queryClient.invalidateQueries({ queryKey: ["cpe-diagnostics"] })
      if (result.success) {
        const details = [
          result.latency_ms != null ? `${result.latency_ms} ms` : null,
          result.packet_loss_pct != null ? `${result.packet_loss_pct}% loss` : null,
        ]
          .filter(Boolean)
          .join(", ")
        toast("success", "CPE ping completed", details || "Ping succeeded.")
      } else {
        toast("error", "CPE ping failed", result.error || "The device did not respond.")
      }
    },
    onError: (err: any) =>
      toast("error", err?.response?.data?.detail || "Failed to ping CPE device"),
  })

  const openPing = () => {
    setPingDeviceId(devices[0]?.id ?? "")
    pingMut.reset()
    setDialog("ping")
  }

  // ---- Reconnect service ----
  const [reconnectSubId, setReconnectSubId] = useState("")

  const reconnectMut = useMutation({
    mutationFn: () => restore(reconnectSubId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["subscriptions", "customer", customer.id] })
      queryClient.invalidateQueries({ queryKey: ["customer", customer.id] })
      toast("success", "Service reconnected", "The subscription has been restored.")
      setDialog(null)
    },
    onError: (err: any) =>
      toast("error", err?.response?.data?.detail || "Failed to reconnect service"),
  })

  const openReconnect = () => {
    setReconnectSubId(suspendedSubs[0]?.id ?? "")
    reconnectMut.reset()
    setDialog("reconnect")
  }

  // ---- Generate invoice ----
  const [invoiceSubId, setInvoiceSubId] = useState("")
  const [invoiceDescription, setInvoiceDescription] = useState("Internet subscription")
  const [invoiceAmount, setInvoiceAmount] = useState("")
  const [invoiceQuantity, setInvoiceQuantity] = useState("1")
  const [invoiceDueDate, setInvoiceDueDate] = useState(addDays(14))
  const [invoiceTaxable, setInvoiceTaxable] = useState(true)

  const invoiceMut = useMutation({
    mutationFn: () =>
      createInvoice({
        customer_id: customer.id,
        subscription_id: invoiceSubId || undefined,
        issue_date: formatDateInput(new Date()),
        due_date: invoiceDueDate,
        items: [
          {
            description: invoiceDescription.trim(),
            quantity: Number(invoiceQuantity),
            unit_price: Number(invoiceAmount),
            is_taxable: invoiceTaxable,
          },
        ],
      }),
    onSuccess: (created) => {
      queryClient.invalidateQueries({ queryKey: ["invoices", "customer", customer.id] })
      queryClient.invalidateQueries({ queryKey: ["invoices", "sub"] })
      toast("success", "Invoice created", `Draft invoice ${created.invoice_number} has been created.`)
      setDialog(null)
    },
    onError: (err: any) =>
      toast("error", err?.response?.data?.detail || "Failed to generate invoice"),
  })

  const openInvoice = () => {
    const sub = customerSubs.find((s) => s.status === "active") ?? customerSubs[0]
    const plan = sub ? planMap.get(sub.plan_id) : undefined
    setInvoiceSubId(sub?.id ?? "")
    setInvoiceDescription(plan?.name ?? "Internet subscription")
    setInvoiceAmount(plan ? String(plan.price) : "")
    setInvoiceQuantity("1")
    setInvoiceDueDate(addDays(14))
    setInvoiceTaxable(true)
    invoiceMut.reset()
    setDialog("invoice")
  }

  // ---- Record payment ----
  const [paymentInvoiceId, setPaymentInvoiceId] = useState("")
  const [paymentAmount, setPaymentAmount] = useState("")
  const [paymentMethod, setPaymentMethod] = useState("mpesa")
  const [paymentTxnCode, setPaymentTxnCode] = useState("")

  const paymentMut = useMutation({
    mutationFn: () =>
      recordPayment(paymentInvoiceId, {
        amount: Number(paymentAmount),
        payment_method: paymentMethod,
        transaction_code: paymentTxnCode.trim() || undefined,
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["invoices", "customer", customer.id] })
      queryClient.invalidateQueries({ queryKey: ["customer", customer.id] })
      queryClient.invalidateQueries({ queryKey: ["subscriptions", "customer", customer.id] })
      toast("success", "Payment recorded", "The invoice balance has been updated.")
      setDialog(null)
    },
    onError: (err: any) =>
      toast("error", err?.response?.data?.detail || "Failed to record payment"),
  })

  const openPayment = () => {
    const invoice = unpaidInvoices[0]
    setPaymentInvoiceId(invoice?.id ?? "")
    setPaymentAmount(invoice ? String(invoice.balance_due) : "")
    setPaymentMethod("mpesa")
    setPaymentTxnCode("")
    paymentMut.reset()
    setDialog("payment")
  }

  const selectPaymentInvoice = (id: string) => {
    setPaymentInvoiceId(id)
    const invoice = unpaidInvoices.find((i) => i.id === id)
    if (invoice) setPaymentAmount(String(invoice.balance_due))
  }

  // ---- Open ticket ----
  const [ticketSubject, setTicketSubject] = useState("")
  const [ticketDescription, setTicketDescription] = useState("")
  const [ticketPriority, setTicketPriority] = useState("medium")

  const ticketMut = useMutation({
    mutationFn: () =>
      createTicket({
        customer_id: customer.id,
        subject: ticketSubject.trim(),
        description: ticketDescription.trim(),
        priority: ticketPriority,
      }),
    onSuccess: (ticket) => {
      queryClient.invalidateQueries({ queryKey: ["tickets", "customer", customer.id] })
      toast("success", "Ticket opened", `Ticket "${ticket.subject}" has been created.`)
      setDialog(null)
    },
    onError: (err: any) =>
      toast("error", err?.response?.data?.detail || "Failed to open ticket"),
  })

  const openTicket = () => {
    setTicketSubject("")
    setTicketDescription("")
    setTicketPriority("medium")
    ticketMut.reset()
    setDialog("ticket")
  }

  const pending =
    stkMut.isPending ||
    pingMut.isPending ||
    reconnectMut.isPending ||
    invoiceMut.isPending ||
    paymentMut.isPending ||
    ticketMut.isPending

  const stkInvoiceOptions = [
    { value: "", label: "No invoice (account payment)" },
    ...unpaidInvoices.map((i: Invoice) => ({
      value: i.id,
      label: `${i.invoice_number} — KES ${i.balance_due.toLocaleString()}`,
    })),
  ]

  const subOptions = customerSubs.map((s: Subscription) => {
    const plan = planMap.get(s.plan_id)
    return { value: s.id, label: plan ? plan.name : `Plan ${s.plan_id.slice(0, 8)}` }
  })

  return (
    <Card className="mb-6">
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2">
          <Zap className="h-4 w-4 text-primary" />
          Quick Actions
        </CardTitle>
        <CardDescription>Common tasks for this customer</CardDescription>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
          <QuickActionButton
            icon={<Smartphone className="h-4 w-4" />}
            label="Send STK prompt"
            onClick={openStk}
          />
          <QuickActionButton
            icon={<Wifi className="h-4 w-4" />}
            label="Ping CPE"
            onClick={openPing}
            disabled={devices.length === 0}
            hint={
              devices.length === 0
                ? "No CPE device is assigned to this customer"
                : "Ping the customer's CPE device"
            }
          />
          <QuickActionButton
            icon={<RotateCcw className="h-4 w-4" />}
            label="Reconnect service"
            onClick={openReconnect}
            disabled={suspendedSubs.length === 0}
            hint={
              suspendedSubs.length === 0
                ? "No suspended subscription to reconnect"
                : "Restore a suspended subscription"
            }
          />
          <QuickActionButton
            icon={<FileText className="h-4 w-4" />}
            label="Generate invoice"
            onClick={openInvoice}
          />
          <QuickActionButton
            icon={<CreditCard className="h-4 w-4" />}
            label="Record payment"
            onClick={openPayment}
            disabled={unpaidInvoices.length === 0}
            hint={
              unpaidInvoices.length === 0
                ? "This customer has no unpaid invoices"
                : "Record a payment against an invoice"
            }
          />
          <QuickActionButton
            icon={<MessageSquarePlus className="h-4 w-4" />}
            label="Open ticket"
            onClick={openTicket}
          />
        </div>
      </CardContent>

      {/* Send STK prompt */}
      <Dialog open={dialog === "stk"} onOpenChange={(open) => !open && setDialog(null)}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Send M-Pesa STK Prompt</DialogTitle>
          </DialogHeader>
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault()
              stkMut.mutate()
            }}
          >
            <FormField label="Invoice (optional)">
              <Select
                options={stkInvoiceOptions}
                value={stkInvoiceId}
                onChange={(e) => {
                  setStkInvoiceId(e.target.value)
                  const invoice = unpaidInvoices.find((i) => i.id === e.target.value)
                  if (invoice) setStkAmount(String(invoice.balance_due))
                }}
              />
            </FormField>
            <FormField label="Amount (KES)" required>
              <Input
                type="number"
                min={1}
                step="0.01"
                value={stkAmount}
                onChange={(e) => setStkAmount(e.target.value)}
                required
              />
            </FormField>
            <FormField label="Phone" required>
              <Input
                value={stkPhone}
                onChange={(e) => setStkPhone(e.target.value)}
                placeholder="e.g. 0712345678"
                required
              />
            </FormField>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setDialog(null)}>
                Cancel
              </Button>
              <Button type="submit" disabled={pending || !stkAmount || !stkPhone}>
                {stkMut.isPending && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
                Send prompt
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Ping CPE */}
      <Dialog open={dialog === "ping"} onOpenChange={(open) => !open && setDialog(null)}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Ping CPE Device</DialogTitle>
          </DialogHeader>
          <div className="space-y-4">
            <FormField label="Device" required>
              <Select
                options={devices.map((d: CpeDevice) => ({
                  value: d.id,
                  label: `${d.model} — ${d.serial_number}`,
                }))}
                value={pingDeviceId}
                onChange={(e) => setPingDeviceId(e.target.value)}
              />
            </FormField>
            {pingMut.data && (
              <div
                className={`rounded-lg border p-3 text-sm ${
                  pingMut.data.success
                    ? "border-success/30 bg-success/5 text-success"
                    : "border-destructive/30 bg-destructive/5 text-destructive"
                }`}
              >
                {pingMut.data.success ? (
                  <div className="space-y-0.5">
                    <p className="font-medium">Ping succeeded</p>
                    <p className="text-xs">
                      Target {pingMut.data.target ?? "—"}
                      {pingMut.data.latency_ms != null
                        ? ` · ${pingMut.data.latency_ms} ms`
                        : ""}
                      {pingMut.data.packet_loss_pct != null
                        ? ` · ${pingMut.data.packet_loss_pct}% loss`
                        : ""}
                    </p>
                  </div>
                ) : (
                  <p className="text-xs">{pingMut.data.error || "Device did not respond"}</p>
                )}
              </div>
            )}
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setDialog(null)}>
                Close
              </Button>
              <Button
                type="button"
                onClick={() => pingMut.mutate()}
                disabled={pingMut.isPending || !pingDeviceId}
              >
                {pingMut.isPending && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
                Ping
              </Button>
            </DialogFooter>
          </div>
        </DialogContent>
      </Dialog>

      {/* Reconnect service */}
      <Dialog open={dialog === "reconnect"} onOpenChange={(open) => !open && setDialog(null)}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Reconnect Service</DialogTitle>
          </DialogHeader>
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault()
              reconnectMut.mutate()
            }}
          >
            <p className="text-sm text-muted-foreground">
              Restore a suspended subscription and bring the customer back online.
            </p>
            <FormField label="Suspended subscription" required>
              <Select
                options={suspendedSubs.map((s) => ({
                  value: s.id,
                  label: planMap.get(s.plan_id)?.name ?? `Plan ${s.plan_id.slice(0, 8)}`,
                }))}
                value={reconnectSubId}
                onChange={(e) => setReconnectSubId(e.target.value)}
              />
            </FormField>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setDialog(null)}>
                Cancel
              </Button>
              <Button type="submit" disabled={pending || !reconnectSubId}>
                {reconnectMut.isPending && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
                Reconnect
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Generate invoice */}
      <Dialog open={dialog === "invoice"} onOpenChange={(open) => !open && setDialog(null)}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Generate Invoice</DialogTitle>
          </DialogHeader>
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault()
              invoiceMut.mutate()
            }}
          >
            {customerSubs.length > 0 && (
              <FormField label="Subscription (optional)">
                <Select
                  options={subOptions}
                  placeholder="No subscription"
                  value={invoiceSubId}
                  onChange={(e) => {
                    setInvoiceSubId(e.target.value)
                    const sub = customerSubs.find((s) => s.id === e.target.value)
                    const plan = sub ? planMap.get(sub.plan_id) : undefined
                    if (plan) {
                      setInvoiceDescription(plan.name)
                      setInvoiceAmount(String(plan.price))
                    }
                  }}
                />
              </FormField>
            )}
            <FormField label="Description" required>
              <Input
                value={invoiceDescription}
                onChange={(e) => setInvoiceDescription(e.target.value)}
                required
              />
            </FormField>
            <div className="grid grid-cols-2 gap-3">
              <FormField label="Unit price (KES)" required>
                <Input
                  type="number"
                  min={0}
                  step="0.01"
                  value={invoiceAmount}
                  onChange={(e) => setInvoiceAmount(e.target.value)}
                  required
                />
              </FormField>
              <FormField label="Quantity" required>
                <Input
                  type="number"
                  min={1}
                  value={invoiceQuantity}
                  onChange={(e) => setInvoiceQuantity(e.target.value)}
                  required
                />
              </FormField>
            </div>
            <FormField label="Due date" required>
              <Input
                type="date"
                value={invoiceDueDate}
                onChange={(e) => setInvoiceDueDate(e.target.value)}
                required
              />
            </FormField>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={invoiceTaxable}
                onChange={(e) => setInvoiceTaxable(e.target.checked)}
                className="h-4 w-4 rounded border-input"
              />
              Apply VAT (16%)
            </label>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setDialog(null)}>
                Cancel
              </Button>
              <Button
                type="submit"
                disabled={
                  pending ||
                  !invoiceDescription.trim() ||
                  !invoiceAmount ||
                  !invoiceDueDate
                }
              >
                {invoiceMut.isPending && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
                Create invoice
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Record payment */}
      <Dialog open={dialog === "payment"} onOpenChange={(open) => !open && setDialog(null)}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Record Payment</DialogTitle>
          </DialogHeader>
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault()
              paymentMut.mutate()
            }}
          >
            <FormField label="Invoice" required>
              <Select
                options={unpaidInvoices.map((i) => ({
                  value: i.id,
                  label: `${i.invoice_number} — balance KES ${i.balance_due.toLocaleString()}`,
                }))}
                value={paymentInvoiceId}
                onChange={(e) => selectPaymentInvoice(e.target.value)}
              />
            </FormField>
            <FormField label="Amount (KES)" required>
              <Input
                type="number"
                min={1}
                step="0.01"
                value={paymentAmount}
                onChange={(e) => setPaymentAmount(e.target.value)}
                required
              />
            </FormField>
            <FormField label="Payment method" required>
              <Select
                options={[
                  { value: "mpesa", label: "M-Pesa" },
                  { value: "cash", label: "Cash" },
                  { value: "bank_transfer", label: "Bank transfer" },
                  { value: "card", label: "Card" },
                ]}
                value={paymentMethod}
                onChange={(e) => setPaymentMethod(e.target.value)}
              />
            </FormField>
            <FormField label="Transaction code (optional)">
              <Input
                value={paymentTxnCode}
                onChange={(e) => setPaymentTxnCode(e.target.value)}
                placeholder="e.g. M-Pesa receipt"
              />
            </FormField>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setDialog(null)}>
                Cancel
              </Button>
              <Button
                type="submit"
                disabled={pending || !paymentInvoiceId || !paymentAmount}
              >
                {paymentMut.isPending && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
                Record payment
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>

      {/* Open ticket */}
      <Dialog open={dialog === "ticket"} onOpenChange={(open) => !open && setDialog(null)}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Open Ticket</DialogTitle>
          </DialogHeader>
          <form
            className="space-y-4"
            onSubmit={(e) => {
              e.preventDefault()
              ticketMut.mutate()
            }}
          >
            <FormField label="Subject" required>
              <Input
                value={ticketSubject}
                onChange={(e) => setTicketSubject(e.target.value)}
                required
              />
            </FormField>
            <FormField label="Description" required>
              <textarea
                className="flex min-h-[96px] w-full rounded-lg border border-input bg-background px-3 py-2 text-sm shadow-sm transition-all duration-150 placeholder:text-muted-foreground/60 hover:border-muted-foreground/30 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:border-ring"
                value={ticketDescription}
                onChange={(e) => setTicketDescription(e.target.value)}
                required
              />
            </FormField>
            <FormField label="Priority" required>
              <Select
                options={[
                  { value: "low", label: "Low" },
                  { value: "medium", label: "Medium" },
                  { value: "high", label: "High" },
                  { value: "urgent", label: "Urgent" },
                ]}
                value={ticketPriority}
                onChange={(e) => setTicketPriority(e.target.value)}
              />
            </FormField>
            <DialogFooter>
              <Button type="button" variant="outline" onClick={() => setDialog(null)}>
                Cancel
              </Button>
              <Button
                type="submit"
                disabled={pending || !ticketSubject.trim() || !ticketDescription.trim()}
              >
                {ticketMut.isPending && <Loader2 className="h-4 w-4 mr-2 animate-spin" />}
                Open ticket
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
    </Card>
  )
}
