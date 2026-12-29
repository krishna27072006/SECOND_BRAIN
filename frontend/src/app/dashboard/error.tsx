"use client";
import { RefreshCw, CloudOff } from "lucide-react";
import { Button } from "@/components/ui/button";
export default function ErrorPage({ reset }: { reset: () => void }) {
  return (
    <main className="min-h-dvh grid place-items-center px-5 text-center">
      <section className="enter max-w-sm">
        <CloudOff className="mx-auto text-muted mb-5" size={28} />
        <h1 role="alert" className="font-medium text-2xl tracking-tight mb-3">
          Unable to load your workspace
        </h1>
        <p className="text-muted mb-6">Check your connection and try again.</p>
        <Button onClick={reset}>
          <RefreshCw size={16} />
          Try again
        </Button>
      </section>
    </main>
  );
}
