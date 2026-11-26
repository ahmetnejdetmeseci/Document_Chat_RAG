import { Slot } from "@radix-ui/react-slot";
import { type ComponentProps } from "react";
import { cn } from "@/lib/utils";

export function Button({className, asChild, ...props}: ComponentProps<"button"> & {asChild?: boolean}) {
  const Component = asChild ? Slot : "button";
  return <Component className={cn("button", className)} {...props} />;
}
