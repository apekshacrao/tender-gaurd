// Owner: Shared | Module: Frontend UI Primitives
import * as React from "react";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { cn } from "../../../lib/utils";

export const Sheet = DialogPrimitive.Root;
export const SheetTrigger = DialogPrimitive.Trigger;
export const SheetClose = DialogPrimitive.Close;

interface SheetContentProps extends React.ComponentPropsWithoutRef<typeof DialogPrimitive.Content> {
  side?: "top" | "right" | "left";
}

export const SheetContent: React.FC<SheetContentProps> = ({
  side = "top",
  className,
  children,
  ...props
}) => {
  const positionClass =
    side === "top"
      ? "inset-x-0 top-0 max-h-[85vh] border-b border-teal/25"
      : side === "right"
        ? "inset-y-0 right-0 h-full w-full max-w-xl border-l border-teal/25 shadow-2xl"
        : "inset-y-0 left-0 h-full w-72 border-r border-teal/25 shadow-2xl";

  return (
    <DialogPrimitive.Portal>
      <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-ink/45 backdrop-blur-[3px] transition-opacity duration-200" />
      <DialogPrimitive.Content
        className={cn(
          "fixed z-50 bg-paper p-6 text-ink transition-transform duration-200 ease-out focus:outline-none overflow-y-auto",
          positionClass,
          className
        )}
        {...props}
      >
        <div className="flex justify-end">
          <DialogPrimitive.Close
            aria-label="Close panel"
            className="inline-flex min-h-[44px] min-w-[44px] items-center justify-center border border-ink text-ink hover:bg-panel focus-visible:outline focus-visible:outline-[3px] focus-visible:outline-teal focus-visible:outline-offset-[3px]"
          >
            <X className="h-4 w-4" />
          </DialogPrimitive.Close>
        </div>
        {children}
      </DialogPrimitive.Content>
    </DialogPrimitive.Portal>
  );
};

export const SheetTitle = DialogPrimitive.Title;
export const SheetDescription = DialogPrimitive.Description;
