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
      "inline-flex flex-wrap items-center gap-1 rounded-[8px] border border-line/85 bg-[#FFFFFF]/90 p-1 shadow-sm",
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
      "min-h-[38px] rounded-[6px] px-4 py-2 text-sm font-medium whitespace-nowrap text-slate cursor-pointer select-none",
      "transition-all duration-150 ease-[cubic-bezier(0.2,0.8,0.2,1)]",
      "hover:text-ink hover:bg-panel/75 active:scale-[0.98]",
      "data-[state=active]:bg-teal data-[state=active]:text-[#FFFFFF] data-[state=active]:shadow-sm",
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
