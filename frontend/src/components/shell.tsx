"use client";
import { usePathname, useSearchParams } from "next/navigation";
import Link from "next/link";
import Library from "./library";
import dynamic from "next/dynamic";
const Insights = dynamic(() => import("./insights"));
const Memory = dynamic(() => import("./memory"));
const KnowledgeGraph = dynamic(() => import("./graph/graph"), {
  loading: () => (
    <div
      role="status"
      aria-label="Loading graph"
      className="skeleton m-6 h-96"
    />
  ),
});
const Chat = dynamic(() => import("./chat/chat"), {
  loading: () => (
    <div
      role="status"
      aria-label="Loading chat"
      className="skeleton m-8 h-32"
    />
  ),
});
import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import {
  Lightbulb,
  Brain,
  Network,
  BookOpen,
  MessageSquareText,
  Settings,
  LayoutDashboard,
  LogOut,
  Search,
  Plus,
  LockKeyhole,
  Menu,
  X,
  ChevronRight,
  PanelLeft,
  FileText,
  Globe,
  Play,
  NotebookPen,
  ChevronsUpDown,
} from "lucide-react";
import type { Profile, Workspace } from "@/lib/session";
import { Button } from "./ui/button";
import { MotionConfig } from "motion/react";

function subscribe(handler: () => void) {
  window.addEventListener("sidebar-change", handler);
  return () => window.removeEventListener("sidebar-change", handler);
}
function collapsed() {
  return document.documentElement.dataset.rail === "true";
}
const links = [
  ["Dashboard", "/dashboard", LayoutDashboard],
  ["Knowledge Library", "/library", BookOpen],
  ["AI Chat", "/chat", MessageSquareText],
  ["Knowledge Graph", "/graph", Network],
  ["Memory", "/memory", Brain],
  ["Insights", "/insights", Lightbulb],
  ["PDFs", "/library?type=pdf", FileText],
  ["Notes", "/library?type=note", NotebookPen],
  ["Websites", "/library?type=website", Globe],
  ["YouTube", "/library?type=youtube", Play],
] as const;
export default function Shell({
  profile,
  workspace,
  brand,
}: {
  profile: Profile;
  workspace: Workspace;
  brand: React.ReactNode;
}) {
  const pathname = usePathname();
  const graph = pathname === "/graph";
  const chat = pathname === "/chat";
  const library = pathname === "/library";
  const params = useSearchParams();
  const small = useSyncExternalStore(subscribe, collapsed, () => false);
  const active =
    pathname === "/insights"
      ? 5
      : pathname === "/memory"
        ? 4
        : graph
          ? 3
          : chat
            ? 2
            : library
              ? ((
                  { pdf: 6, note: 7, website: 8, youtube: 9 } as Record<
                    string,
                    number
                  >
                )[params.get("type") ?? ""] ?? 1)
              : 0;
  const title =
    pathname === "/insights"
      ? "Insights"
      : pathname === "/memory"
        ? "Memory"
        : graph
          ? "Knowledge Graph"
          : chat
            ? "AI Chat"
            : library
              ? "Knowledge Library"
              : "Dashboard";
  const initials = profile.name
    .split(/\s+/)
    .slice(0, 2)
    .map((n) => n[0])
    .join("")
    .toUpperCase();
  const searchLink = useRef<HTMLAnchorElement>(null);
  useEffect(() => {
    function shortcut(e: KeyboardEvent) {
      if (
        (e.ctrlKey || e.metaKey) &&
        e.key.toLowerCase() === "k" &&
        !document.querySelector("dialog[open]")
      ) {
        e.preventDefault();
        searchLink.current?.click();
      }
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, []);
  const account = useRef<HTMLDialogElement>(null);
  const drawer = useRef<HTMLDialogElement>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    const desktop = window.matchMedia("(min-width:1024px)");
    function closeDrawer() {
      if (desktop.matches) drawer.current?.close();
    }
    desktop.addEventListener("change", closeDrawer);
    return () => desktop.removeEventListener("change", closeDrawer);
  }, []);
  function showProfile() {
    drawer.current?.close();
    // Keep the closing drawer out of the accessibility tree during its exit animation.
    drawer.current?.setAttribute("aria-hidden", "true");
    account.current?.showModal();
  }
  useEffect(() => {
    async function check() {
      if (document.hidden) return;
      try {
        const result = await fetch("/api/v1/auth/me", { cache: "no-store" });
        if (result.status === 401) window.location.replace("/login?expired=1");
        else if (result.ok && (await result.json()).id !== profile.id)
          window.location.reload();
      } catch {
        /* A temporary network outage shouldn't sign the user out. */
      }
    }
    const timer = setInterval(check, 60000);
    window.addEventListener("pageshow", check);
    document.addEventListener("visibilitychange", check);
    return () => {
      clearInterval(timer);
      window.removeEventListener("pageshow", check);
      document.removeEventListener("visibilitychange", check);
    };
  }, [profile.id]);
  async function logout() {
    setBusy(true);
    try {
      const res = await fetch("/api/v1/auth/logout", { method: "POST" });
      if (res.ok || res.status === 401) {
        window.location.replace("/login");
        return;
      }
    } catch {}
    setBusy(false);
    setError("Sign out failed. Please try again.");
  }

  function navigation(rail: boolean) {
    return (
      <div
        className={
          "flex flex-col h-full overflow-y-auto overflow-x-hidden p-3 " +
          (rail ? "[&_.caption]:hidden [&_svg+span]:hidden" : "")
        }
      >
        <div className="flex items-center justify-between h-10 px-2 mb-7">
          {brand}
          <button
            aria-label="Close menu"
            className="icon-btn lg:hidden"
            onClick={() => drawer.current?.close()}
          >
            <X size={18} />
          </button>
        </div>
        <nav className="space-y-1" aria-label="Workspace">
          {links.map(([label, href, Icon], index) => (
            <div key={href}>
              {index === 6 && (
                <div className="mt-6 mb-2 border-t pt-5">
                  <p className="caption px-3 eyebrow">Collections</p>
                </div>
              )}
              <Link
                href={href}
                aria-label={label}
                title={rail ? label : undefined}
                onClick={() => drawer.current?.close()}
                aria-current={active === index ? "page" : undefined}
                className={
                  "flex gap-3 items-center px-3 h-10 whitespace-nowrap rounded-lg font-medium " +
                  (active === index
                    ? "bg-accent/10 text-accent"
                    : "text-muted hover:text-ink hover:bg-raised")
                }
              >
                <Icon size={17} strokeWidth={1.8} />
                <span className="caption">{label}</span>
              </Link>
            </div>
          ))}
        </nav>
        <div className="mt-auto pt-6">
          <button
            aria-label="Settings"
            title="Settings"
            className="w-full flex h-10 items-center px-3 gap-3 rounded-lg text-muted hover:text-ink hover:bg-raised"
            onClick={showProfile}
          >
            <Settings size={17} />
            <span className="caption">Settings</span>
          </button>
          <div className="mt-3 pt-3 border-t">
            <button
              title="Open profile"
              className="flex w-full items-center p-1.5 gap-2.5 hover:bg-raised rounded-lg text-left"
              onClick={showProfile}
            >
              <span className="sr-only">Open profile</span>
              <span className="rounded-full bg-accent/15 text-accent font-semibold text-xs size-8 grid place-items-center shrink-0">
                {initials}
              </span>
              <span className="caption truncate font-medium flex-1">
                {profile.name}
                <span className="block text-xs text-muted font-normal truncate">
                  {profile.email}
                </span>
              </span>
              {!rail && <ChevronsUpDown size={15} className="text-muted" />}
            </button>
          </div>
        </div>
      </div>
    );
  }
  return (
    <MotionConfig reducedMotion="user">
      <div className="flex min-h-dvh">
        <aside
          className={
            "sticky top-0 hidden lg:block shrink-0 h-dvh bg-panel border-r transition-[width] duration-200 ease-ui " +
            (small ? "w-[69px]" : "w-[236px]")
          }
        >
          {navigation(small)}
        </aside>
        <dialog
          ref={drawer}
          onClick={(e) => {
            if (
              e.target === e.currentTarget &&
              e.clientX > e.currentTarget.getBoundingClientRect().right
            )
              drawer.current?.close();
          }}
          aria-label="Navigation"
          className="drawer m-0 h-dvh max-h-dvh w-72 p-0 rounded-none"
        >
          {navigation(false)}
        </dialog>
        <div className="flex-1 min-w-0">
          <header className="sticky top-0 z-10 border-b h-15 flex items-center gap-2 sm:gap-4 px-3 md:px-6 bg-canvas">
            <button
              aria-label="Open menu"
              className="icon-btn lg:hidden"
              onClick={() => {
                if (drawer.current) {
                  drawer.current.removeAttribute("aria-hidden");
                  drawer.current.showModal();
                }
              }}
            >
              <Menu size={18} />
            </button>
            <button
              aria-expanded={!small}
              aria-label={small ? "Expand sidebar" : "Collapse sidebar"}
              title={small ? "Expand sidebar" : "Collapse sidebar"}
              className="icon-btn hidden lg:grid"
              onClick={() => {
                document.documentElement.dataset.rail = String(!small);
                window.dispatchEvent(new Event("sidebar-change"));
              }}
            >
              <PanelLeft size={18} />
            </button>
            <span className="hidden sm:flex gap-3 items-center text-muted text-[13px]">
              <LockKeyhole size={14} />
              {workspace.name}
              <ChevronRight size={13} />
            </span>
            <span className="font-medium text-[13px] truncate">{title}</span>
            <div className="ml-auto flex items-center gap-2 sm:gap-4">
              <a
                className="inline-flex h-9 gap-2 items-center px-2 rounded-lg text-muted hover:text-ink hover:bg-raised text-[13px]"
                ref={searchLink}
                href="/library?search=1"
                aria-keyshortcuts="Control+k Meta+k"
              >
                <Search size={16} />
                <span className="sr-only md:not-sr-only">Search</span>
                <kbd className="hidden xl:block text-[10px] border rounded px-1">
                  Ctrl K
                </kbd>
              </a>
              <Button className="h-9 px-2.5 sm:px-3 text-[13px]" asChild>
                <a href="/library?add=1" aria-label="Add resource">
                  <Plus size={16} />
                  <span className="hidden sm:inline">Add resource</span>
                </a>
              </Button>
            </div>
          </header>
          {pathname === "/insights" ? (
            <Insights />
          ) : pathname === "/memory" ? (
            <Memory />
          ) : graph ? (
            <KnowledgeGraph />
          ) : chat ? (
            <Chat />
          ) : (
            <main
              key={title}
              className="max-w-[1080px] mx-auto px-5 sm:px-9 lg:px-12 py-7 sm:py-10 enter"
            >
              {!library && (
                <div className="flex justify-between items-center gap-3 mb-7">
                  <div className="min-w-0">
                    <h1 className="text-[28px] sm:text-[32px] leading-tight font-semibold tracking-[-.045em] wrap-anywhere">
                      Welcome, {profile.name.split(/\s/)[0]}
                    </h1>
                    <p className="text-muted mt-2">
                      Pick up where you left off or add something new.
                    </p>
                  </div>
                  <Button
                    variant="ghost"
                    className="hidden sm:flex text-[13px] shrink-0"
                    onClick={showProfile}
                  >
                    View profile
                    <ChevronRight size={15} />
                  </Button>
                </div>
              )}
              <Library compact={!library} />
            </main>
          )}
        </div>
        <dialog ref={account} aria-label="Account settings">
          <div className="flex items-center justify-between mb-6">
            <h2 className="font-semibold text-lg tracking-tight">
              Your profile
            </h2>
            <button
              aria-label="Close settings"
              className="icon-btn"
              onClick={() => account.current?.close()}
            >
              <X size={18} />
            </button>
          </div>
          <div className="flex items-center gap-4 mb-6">
            <span className="bg-accent/10 text-accent font-semibold text-lg rounded-full size-14 grid place-items-center shrink-0">
              {initials}
            </span>
            <div className="min-w-0 wrap-anywhere">
              <div className="font-medium text-base">{profile.name}</div>
              <p className="text-muted">{profile.email}</p>
            </div>
          </div>
          <div className="bg-field border p-4 rounded-xl space-y-2 text-[13px]">
            <div className="flex items-center gap-2 font-medium">
              <LockKeyhole size={15} className="text-accent" />
              Workspace privacy
            </div>
            <p className="text-muted">
              Only you have access to this workspace.
            </p>
            <p className="text-muted">
              Created{" "}
              {new Date(workspace.created_at).toLocaleDateString("en-US", {
                dateStyle: "long",
                timeZone: "UTC",
              })}
            </p>
          </div>
          <p className="mt-6 mb-3 text-muted text-[13px]">
            Signing out ends all sessions on this account.
          </p>
          {error && (
            <p role="alert" className="text-danger">
              {error}
            </p>
          )}
          <Button
            className="w-full"
            variant="outline"
            disabled={busy}
            onClick={logout}
          >
            <LogOut size={15} />
            Sign out
          </Button>
        </dialog>
      </div>
    </MotionConfig>
  );
}
