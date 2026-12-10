"use client";

import { useEffect, useRef, useState } from "react";

/**
 * Move focus to a form-level alert after it has rendered. Call `focusAlert()` whenever a new
 * error is set; the effect runs after React commits, so the element exists when focused.
 */
export function useFocusAlert<T extends HTMLElement = HTMLDivElement>() {
  const ref = useRef<T>(null);
  const [seq, setSeq] = useState(0);
  useEffect(() => {
    if (seq > 0) ref.current?.focus();
  }, [seq]);
  return [ref, () => setSeq((n) => n + 1)] as const;
}
