import { cva, type VariantProps } from "class-variance-authority";
import * as React from "react";
import { cn } from "@/lib/utils";

// shadcn-style button (ink primary, line secondary). Motion: only `:active` scale(0.97).
export const buttonVariants = cva(
  "inline-flex shrink-0 items-center justify-center gap-2 whitespace-nowrap rounded-[9px] font-medium transition-transform duration-100 ease-out select-none active:scale-[0.97] disabled:pointer-events-none disabled:opacity-50 [&_svg]:size-4 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        default: "bg-ink text-paper hover:bg-ink2",
        secondary: "bg-wash text-ink hover:bg-sunken",
        ghost: "text-ink2 hover:bg-wash hover:text-ink",
        accent: "bg-urgent text-surface hover:bg-urgent-strong",
        link: "text-ink underline underline-offset-4 hover:text-ink2 active:scale-100",
      },
      size: {
        default: "h-10 px-4 text-sm",
        sm: "h-8 rounded-lg px-3 text-[13px]",
        lg: "h-11 px-5 text-[15px]",
        icon: "size-9",
      },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {}

export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, type = "button", ...props }, ref) => (
    <button ref={ref} type={type} className={cn(buttonVariants({ variant, size }), className)} {...props} />
  ),
);
Button.displayName = "Button";
