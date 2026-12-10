"use client";

import { useEffect, useState } from "react";
import { marketApi } from "@/lib/market-api";
import { marketErrorMessage, type Catalogue } from "@/lib/market-client";

export type CommoditiesState =
  | { status: "loading" }
  | { status: "error"; message: string }
  | { status: "ready"; catalogue: Catalogue };

/** The series catalogue from the server, loaded once per page. `retry` reloads it. */
export function useCommodities(): { state: CommoditiesState; retry: () => void } {
  const [state, setState] = useState<CommoditiesState>({ status: "loading" });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let cancelled = false;
    marketApi
      .commodities()
      .then((catalogue) => {
        if (!cancelled) setState({ status: "ready", catalogue });
      })
      .catch((e) => {
        if (!cancelled) setState({ status: "error", message: marketErrorMessage(e) });
      });
    return () => {
      cancelled = true;
    };
  }, [attempt]);
  return {
    state,
    retry: () => {
      setState({ status: "loading" });
      setAttempt((n) => n + 1);
    },
  };
}

/** "maize grain (white)" -> "Maize grain (white)". Display only. */
export function commodityLabel(name: string): string {
  return name ? `${name[0].toUpperCase()}${name.slice(1)}` : name;
}
