import { type ReactNode } from "react";
import {
  MutationCache,
  QueryCache,
  QueryClient,
  QueryClientProvider,
  useMutation,
  useQuery,
  useQueryClient,
  type FetchQueryOptions,
  type QueryKey,
} from "@tanstack/react-query";

import { ApiError, getApiToken, setApiToken } from "./api/client";

export { useMutation, useQuery, useQueryClient };

function handleGlobalApiError(error: unknown): void {
  if (
    error instanceof ApiError &&
    error.status === 401 &&
    typeof window !== "undefined" &&
    getApiToken() &&
    window.location.pathname !== "/login"
  ) {
    setApiToken("");
    window.location.assign("/login");
  }
}

export const queryClient = new QueryClient({
  queryCache: new QueryCache({
    onError: handleGlobalApiError,
  }),
  mutationCache: new MutationCache({
    onError: handleGlobalApiError,
  }),
  defaultOptions: {
    queries: {
      staleTime: 10_000,
      retry: (failureCount, error) => {
        if (
          error instanceof ApiError &&
          (error.status === 401 || error.status === 403 || error.status === 404)
        ) {
          return false;
        }
        return failureCount < 1;
      },
      refetchOnWindowFocus: true,
    },
  },
});

/**
 * Non-throwing prefetch helper for React Router clientLoaders.
 * Uses ensureQueryData (non-deprecated) and swallows errors so the route can
 * render its error/offline UI via useQuery.
 */
export async function prefetchRouteQuery<
  TQueryFnData = unknown,
  TError = Error,
  TData = TQueryFnData,
  TQueryKey extends QueryKey = QueryKey,
>(
  options: FetchQueryOptions<TQueryFnData, TError, TData, TQueryKey>
): Promise<void> {
  await queryClient.ensureQueryData(options).catch(() => undefined);
}

export function QueryProvider({ children }: { children: ReactNode }) {
  return (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );
}
