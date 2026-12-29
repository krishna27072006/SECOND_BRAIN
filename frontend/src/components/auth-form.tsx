"use client";
import { useState, type FormEvent } from "react";
import Link from "next/link";
import { ArrowRight, Eye, EyeOff, LoaderCircle } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";
import { Button } from "./ui/button";

export default function AuthForm({
  register = false,
  expired = false,
}: {
  register?: boolean;
  expired?: boolean;
}) {
  const [visible, setVisible] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const reduce = useReducedMotion();
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy) return;
    const body = Object.fromEntries(new FormData(event.currentTarget));
    setBusy(true);
    setError("");
    try {
      const response = await fetch(
        "/api/v1/auth/" + (register ? "register" : "login"),
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
      );
      if (response.ok) {
        window.location.replace("/dashboard");
        return;
      }
      setError((await response.json()).detail || "Please try again.");
    } catch {
      setError("Unable to connect. Please try again.");
    }
    setBusy(false);
  }
  return (
    <motion.form
      className="enter"
      initial={false}
      aria-busy={busy}
      animate={{ opacity: busy ? 0.92 : 1 }}
      transition={{ duration: reduce ? 0 : 0.2 }}
      onSubmit={submit}
    >
      <h1 className="text-[32px] leading-tight font-semibold tracking-[-.045em]">
        {register ? "Create your account" : "Welcome back"}
      </h1>
      <p className="text-muted mt-2 mb-8 text-[15px]">
        {register
          ? "Set up your private workspace."
          : expired
            ? "Your session expired. Please sign in again."
            : "Sign in to your SecondBrain workspace."}
      </p>
      <div className="space-y-5 font-medium">
        {register && (
          <label className="block">
            Name
            <input
              required
              name="name"
              maxLength={80}
              pattern=".*\S.*"
              autoComplete="name"
              placeholder="Your name"
            />
          </label>
        )}
        <label className="block">
          Email address
          <input
            required
            name="email"
            type="email"
            autoCapitalize="none"
            spellCheck={false}
            autoComplete="email"
            placeholder="you@example.com"
          />
        </label>
        <div className="relative">
          <label>
            Password
            <input
              required
              className="pr-12"
              name="password"
              aria-invalid={!!error && error.includes("Incorrect")}
              type={visible ? "text" : "password"}
              autoComplete={register ? "new-password" : "current-password"}
              minLength={12}
              maxLength={128}
              placeholder={
                register ? "At least 12 characters" : "Enter your password"
              }
            />
          </label>
          <button
            type="button"
            className="absolute right-0 bottom-0 p-3 text-muted hover:text-ink"
            aria-label={visible ? "Hide password" : "Show password"}
            onClick={() => setVisible(!visible)}
          >
            {visible ? <EyeOff size={19} /> : <Eye size={19} />}
          </button>
        </div>
      </div>
      {error && (
        <p
          role="alert"
          className="mt-5 rounded-lg bg-danger/5 border border-danger/25 text-danger px-3 py-2.5 enter"
        >
          {error}
        </p>
      )}
      <Button disabled={busy} className="mt-7 h-11 w-full">
        {busy ? (
          <>
            <LoaderCircle size={17} className="animate-spin" />
            Please wait…
          </>
        ) : (
          <>
            {register ? "Create account" : "Sign in"}
            <ArrowRight size={17} />
          </>
        )}
      </Button>
      <p className="mt-7 text-center text-muted">
        {register ? "Already have an account?" : "New to SecondBrain?"}{" "}
        <Link
          className="font-medium text-accent hover:underline"
          href={register ? "/login" : "/register"}
        >
          {register ? "Sign in" : "Create account"}
        </Link>
      </p>
    </motion.form>
  );
}
