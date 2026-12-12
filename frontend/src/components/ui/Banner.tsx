import type { ReactNode } from "react";
import { X } from "lucide-react";

type BannerProps = {
  kind: "error" | "notice";
  message: string;
  onDismiss: () => void;
  action?: ReactNode;
};

export function Banner({ kind, message, onDismiss, action }: BannerProps) {
  if (!message) return null;
  return (
    <div
      className={`${kind === "error" ? "error-banner" : "notice-banner"}`}
      role={kind === "error" ? "alert" : "status"}
    >
      <span>{message}</span>
      {action}
      <button onClick={onDismiss} aria-label="Dismiss message" type="button">
        <X size={15} />
      </button>
    </div>
  );
}
