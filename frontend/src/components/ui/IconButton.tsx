import type { ButtonHTMLAttributes, ReactNode } from "react";

type IconButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  label: string;
  children: ReactNode;
};

export function IconButton({
  label,
  children,
  ...props
}: IconButtonProps) {
  return (
    <button className="icon-button" aria-label={label} type="button" {...props}>
      {children}
    </button>
  );
}
