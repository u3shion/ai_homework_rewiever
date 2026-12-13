import { useEffect, useRef } from "react";
import { createPortal } from "react-dom";

import { Icon } from "./Icon";

export interface ToastNotice {
  id: number;
  message: string;
  tone: "success" | "error" | "warning";
}

export function Toast({ notice, onClose }: { notice: ToastNotice | null; onClose: () => void }) {
  const onCloseRef = useRef(onClose);

  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  useEffect(() => {
    if (!notice) return;
    const timer = window.setTimeout(() => onCloseRef.current(), 2200);
    return () => window.clearTimeout(timer);
  }, [notice?.id]);

  if (!notice) return null;

  return createPortal(
    <div className="toast-viewport" aria-live="polite" aria-atomic="true">
      <div className={`toast toast--${notice.tone}`} role={notice.tone === "error" || notice.tone === "warning" ? "alert" : "status"}>
        <span className="toast__icon"><Icon name={notice.tone === "success" ? "check" : "alert"} size={19} /></span>
        <span>{notice.message}</span>
        <button type="button" className="toast__close" aria-label="Закрыть уведомление" onClick={onClose}><Icon name="close" size={17} /></button>
      </div>
    </div>,
    document.body,
  );
}
