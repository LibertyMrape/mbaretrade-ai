"use client";

import Link from "next/link";
import { LogOut, Sprout, UserRound } from "lucide-react";
import { MARKET_TOOLS } from "@/components/market/market-frame";
import { useState } from "react";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuGroup,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { cn } from "@/lib/utils";
import { useOptionalAuth } from "./auth-gate";

/** "Tendai Moyo" -> "TM"; "tendai" -> "T". Falls back to the email's first letter. */
export function initials(displayName: string, email: string): string {
  const words = displayName.trim().split(/\s+/).filter(Boolean);
  const letters = words.length >= 2 ? [words[0], words[words.length - 1]] : words.slice(0, 1);
  const out = letters.map((w) => [...w][0] ?? "").join("").toUpperCase();
  return out || (email[0] ?? "?").toUpperCase();
}

export function Avatar({ name, email, className }: { name: string; email: string; className?: string }) {
  return (
    <span
      aria-hidden
      className={cn(
        "grid size-8 shrink-0 place-items-center rounded-full bg-primary text-xs font-semibold tracking-wide text-primary-foreground select-none",
        className,
      )}
    >
      {initials(name, email)}
    </span>
  );
}

/** Avatar menu in the site header: who is signed in, Account, Sign out. Renders nothing signed-out. */
export function UserMenu() {
  const auth = useOptionalAuth();
  const [signingOut, setSigningOut] = useState(false);
  if (!auth) return null;
  const { user } = auth.me;
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        className="grid size-8 place-items-center rounded-full outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50 max-sm:size-9"
        aria-label={`Account menu for ${user.display_name}`}
      >
        <Avatar name={user.display_name} email={user.email} className="size-8 text-xs" />
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-64">
        <DropdownMenuLabel className="flex items-center gap-3 py-2 font-normal">
          <Avatar name={user.display_name} email={user.email} className="size-9" />
          <span className="grid min-w-0">
            <span className="truncate text-sm font-medium">{user.display_name}</span>
            <span className="truncate text-xs text-muted-foreground">{user.email}</span>
          </span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuGroup>
          <DropdownMenuItem asChild>
            <Link href="/account">
              <UserRound aria-hidden />
              Account
            </Link>
          </DropdownMenuItem>
        </DropdownMenuGroup>
        <DropdownMenuSeparator className="lg:hidden" />
        <DropdownMenuGroup className="lg:hidden">
          <DropdownMenuItem asChild>
            <Link href="/intelligence">
              <Sprout aria-hidden />
              Market AI
            </Link>
          </DropdownMenuItem>
          {MARKET_TOOLS.map(({ href, label, icon: Icon }) => (
            <DropdownMenuItem key={href} asChild>
              <Link href={href}>
                <Icon aria-hidden />
                {label}
              </Link>
            </DropdownMenuItem>
          ))}
        </DropdownMenuGroup>
        <DropdownMenuSeparator />
        <DropdownMenuItem
          disabled={signingOut}
          onSelect={() => {
            setSigningOut(true);
            void auth.signOut();
          }}
        >
          <LogOut aria-hidden />
          {signingOut ? "Signing out…" : "Sign out"}
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
