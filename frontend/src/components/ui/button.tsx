import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { twMerge } from "tailwind-merge";

const variants = cva(
  "press inline-flex items-center justify-center gap-2 rounded-lg h-10 px-4 text-sm font-medium disabled:opacity-65",
  {
    variants: {
      variant: {
        default: "bg-action text-on-action hover:bg-accent",
        ghost: "hover:bg-raised text-muted hover:text-ink",
        outline: "border border-edge hover:bg-raised",
      },
    },
    defaultVariants: { variant: "default" },
  },
);

export function Button({
  variant,
  className,
  asChild,
  ...props
}: React.ComponentProps<"button"> &
  VariantProps<typeof variants> & { asChild?: boolean }) {
  const Component = asChild ? Slot : "button";
  return (
    <Component
      className={twMerge(variants({ variant }), className)}
      {...props}
    />
  );
}
