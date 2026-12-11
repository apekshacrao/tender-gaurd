// Owner: Shared | Module: Frontend UI Primitives
import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { Loader2 } from "lucide-react";
import { cn } from "../../../lib/utils";

const buttonVariants = cva(
  [
    "inline-flex items-center justify-center gap-2 whitespace-nowrap font-sans text-sm font-medium",
    "min-h-[44px] px-[20px] py-[12px] rounded-[6px] cursor-pointer select-none",
    "transition-all duration-150 ease-out",
    "hover:-translate-y-[1px] hover:shadow-md active:translate-y-[1px] active:scale-[0.95] active:shadow-none",
    "focus-visible:outline focus-visible:outline-[3px] focus-visible:outline-teal focus-visible:outline-offset-[3px]",
    "disabled:pointer-events-none disabled:opacity-55 disabled:transform-none disabled:shadow-none",
  ].join(" "),
  {
    variants: {
      variant: {
        primary:
          "bg-teal text-[#FFFFFF] border border-teal shadow-sm hover:bg-[#0F766E] hover:border-[#0F766E]",
        secondary:
          "bg-[#FFFFFF] text-ink border border-ink shadow-sm hover:bg-ink hover:text-[#FFFFFF]",
        destructive:
          "bg-[#FFFFFF] text-alert border border-alert shadow-sm hover:bg-alert hover:text-[#FFFFFF]",
        destructiveConfirmed:
          "bg-alert text-[#FFFFFF] border border-alert shadow-sm hover:opacity-90",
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
        {loading && (
          <Loader2
            className="h-4 w-4 animate-spin shrink-0"
            aria-hidden="true"
          />
        )}
        <span className="inline-flex items-center justify-center gap-2">
          {children}
        </span>
      </Comp>
    );
  }
);

Button.displayName = "Button";
