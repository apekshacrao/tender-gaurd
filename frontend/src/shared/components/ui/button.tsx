// Owner: Shared | Module: Frontend UI Primitives
import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "../../../lib/utils";

const buttonVariants = cva(
  [
    "inline-flex items-center justify-center gap-2 whitespace-nowrap font-sans text-sm font-medium",
    "min-h-[44px] px-[20px] py-[12px] rounded-none",
    "transition-[background-color,color,border-color,transform] duration-[180ms] ease-[cubic-bezier(0.2,0.8,0.2,1)]",
    "active:scale-[0.98] active:duration-[90ms]",
    "focus-visible:outline focus-visible:outline-[3px] focus-visible:outline-teal focus-visible:outline-offset-[3px]",
    "disabled:pointer-events-none disabled:opacity-55",
  ].join(" "),
  {
    variants: {
      variant: {
        primary: "bg-ink text-paper border border-ink hover:bg-slate hover:border-slate",
        secondary: "bg-transparent text-ink border border-ink hover:bg-panel",
        destructive: "bg-transparent text-alert border border-alert hover:bg-panel",
        destructiveConfirmed: "bg-alert text-paper border border-alert hover:opacity-90",
      },
      size: {
        default: "min-h-[44px] px-[20px] py-[12px]",
        icon: "min-h-[44px] min-w-[44px] px-[12px] py-[12px]",
      },
    },
    defaultVariants: {
      variant: "primary",
      size: "default",
    },
  }
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
  loading?: boolean;
  confirmed?: boolean;
}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  (
    {
      className,
      variant,
      size,
      asChild = false,
      loading = false,
      confirmed = false,
      disabled,
      children,
      ...props
    },
    ref
  ) => {
    const Comp = asChild ? Slot : "button";
    const resolvedVariant =
      variant === "destructive" && confirmed ? "destructiveConfirmed" : variant;

    if (asChild) {
      return (
        <Comp
          ref={ref}
          className={cn(buttonVariants({ variant: resolvedVariant, size }), className)}
          {...props}
        >
          {children}
        </Comp>
      );
    }

    return (
      <Comp
        ref={ref}
        disabled={Boolean(disabled || loading)}
        aria-busy={loading || undefined}
        className={cn(buttonVariants({ variant: resolvedVariant, size }), className)}
        {...props}
      >
        <span className="relative inline-flex items-center justify-center">
          <span className={cn("inline-flex items-center justify-center gap-2", loading && "invisible")}>
            {children}
          </span>
          {loading && (
            <span
              aria-hidden="true"
              className="absolute inset-0 flex items-center justify-center"
            >
              <span className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent" />
            </span>
          )}
        </span>
      </Comp>
    );
  }
);

Button.displayName = "Button";
