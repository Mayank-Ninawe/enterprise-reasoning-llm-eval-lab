import { useCallback, useRef, useState } from "react";
import type { ToastMessage, ToastTone } from "../types";

export function useToast() {
  const [toasts, setToasts] = useState<ToastMessage[]>([]);
  const timersRef = useRef<Record<string, number>>({});

  const dismissToast = useCallback((id: string) => {
    const timer = timersRef.current[id];
    if (timer) {
      window.clearTimeout(timer);
      delete timersRef.current[id];
    }
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const notify = useCallback(
    (message: string, tone: ToastTone = "success") => {
      const id = `toast-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setToasts((prev) => [...prev.slice(-3), { id, message, tone }]);

      const timer = window.setTimeout(() => {
        dismissToast(id);
      }, 3600);
      timersRef.current[id] = timer;
    },
    [dismissToast]
  );

  return { toasts, notify, dismissToast };
}
