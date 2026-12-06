import type { User } from "@/services/auth"

function cleanWord(word: string) {
  return word.length > 0 ? word.charAt(0).toUpperCase() + word.slice(1) : word
}

export function getUserDisplayName(user: Pick<User, "email">): string {
  const email = user.email ?? ""
  const local = email.split("@")[0] ?? ""
  const words = local.split(/[._\-+]+/).filter(Boolean).map(cleanWord)
  return words.length > 0 ? words.join(" ") : email || "User"
}

export function getUserInitials(user: Pick<User, "email">): string {
  const name = getUserDisplayName(user)
  const parts = name.split(/\s+/).filter(Boolean)
  if (parts.length >= 2) {
    return `${parts[0].charAt(0)}${parts[1].charAt(0)}`.toUpperCase()
  }
  return name.charAt(0).toUpperCase() || "U"
}

export function formatRole(role?: string): string {
  if (!role) return "User"
  return cleanWord(role)
}
