import { DependencyList, useCallback, useEffect, useState } from "react";

interface QueryState<T> {
  data: T | null;
  error: string | null;
  loading: boolean;
  refetch: (options?: { silent?: boolean }) => Promise<void>;
}

export function useApiQuery<T>(
  loader: () => Promise<T>,
  dependencies: DependencyList = [],
): QueryState<T> {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const refetch = useCallback(async (options?: { silent?: boolean }) => {
    if (!options?.silent) setLoading(true);
    setError(null);
    try {
      setData(await loader());
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось загрузить данные");
    } finally {
      if (!options?.silent) setLoading(false);
    }
    // The caller controls invalidation through dependencies.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, dependencies);

  useEffect(() => {
    void refetch();
  }, [refetch]);

  return { data, error, loading, refetch };
}
