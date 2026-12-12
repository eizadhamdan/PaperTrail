import type { ReactNode } from "react";
import { X } from "lucide-react";

type BannerProps = {
  kind: "error" | "notice";
  message: string;
  onDismiss: () => void;
  action?: ReactNode;
  className?: string;
};

export function Banner({
  kind,
  message,
  onDismiss,
  action,
  className = "",
}: BannerProps) {
  if (!message) return null;
  const appearance =
    kind === "error"
      ? "border-[#ecd2c8] bg-[#fbf0ec] text-[#8b4b3b]"
      : "border-[#d5e4d7] bg-[#eff6ef] text-[#356348]";
  return (
    <div
      className={`flex items-center justify-between gap-3 rounded-[7px] border px-3 py-2.5 text-[13px] leading-[1.5] ${appearance} ${className}`}
      role={kind === "error" ? "alert" : "status"}
    >
      <span>{message}</span>
      {action}
      <button
        className="grid h-6 w-6 shrink-0 cursor-pointer place-items-center rounded-[5px] border-0 bg-transparent p-0 text-inherit"
        onClick={onDismiss}
        aria-label="Dismiss message"
        type="button"
      >
        <X size={15} />
      </button>
    </div>
  );
}
