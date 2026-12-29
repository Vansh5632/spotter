import type { ComponentProps } from "react";
import { twMerge } from "tailwind-merge";

export function Input({ className, ...props }: ComponentProps<"input">) {
  return (
    <input
      data-slot="input"
      className={twMerge(
        "h-11 w-full min-w-0 rounded-lg border border-line bg-white px-3 text-sm font-semibold aria-invalid:border-red-600",
        className,
      )}
      {...props}
    />
  );
}
