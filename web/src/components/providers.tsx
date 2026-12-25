"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useState, type ReactNode } from "react";

export function Providers({ children }: { children: ReactNode }) {
  const [client] = useState(
    () =>
      new QueryClient({
        defaultOptions: {
          queries: {
            // Section switching stays instant: cached data is reused on mount
            // instead of firing a fresh burst of requests every navigation.
            refetchOnMount: false,
            refetchOnWindowFocus: false,
            retry: 0,
            staleTime: 30_000,
            gcTime: 5 * 60_000,
          },
        },
      }),
  );
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
