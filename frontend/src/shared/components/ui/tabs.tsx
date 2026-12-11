// Owner: Shared | Module: Frontend UI Primitives
import * as React from "react";
import * as TabsPrimitive from "@radix-ui/react-tabs";
import { cn } from "../../../lib/utils";

export const Tabs = TabsPrimitive.Root;

export const TabsList: React.FC<
  React.ComponentPropsWithoutRef<typeof TabsPrimitive.List>
> = ({ className, ...props }) => (
  <TabsPrimitive.List
    className={cn(
      "inline-flex flex-wrap items-center gap-1 border-b border-line pb-1",
      className
    )}
    {...props}
  />
);

export const TabsTrigger: React.FC<
  React.ComponentPropsWithoutRef<typeof TabsPrimitive.Trigger>
> = ({ className, ...props }) => (
  <TabsPrimitive.Trigger
    className={cn(
      "min-h-[44px] px-[20px] py-[12px] text-sm font-medium whitespace-nowrap text-slate border-b-2 border-transparent",
      "transition-colors duration-[180ms] ease-[cubic-bezier(0.2,0.8,0.2,1)]",
      "hover:text-ink hover:bg-panel",
      "data-[state=active]:border-ink data-[state=active]:text-ink",
      "focus-visible:outline focus-visible:outline-[3px] focus-visible:outline-teal focus-visible:outline-offset-[3px]",
      className
    )}
    {...props}
  />
);

export const TabsContent: React.FC<
  React.ComponentPropsWithoutRef<typeof TabsPrimitive.Content>
> = ({ className, ...props }) => (
  <TabsPrimitive.Content className={cn("pt-4 focus-visible:outline-none", className)} {...props} />
);
