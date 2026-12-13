import { useEffect } from "react";

import { apiRequest } from "../api/client";
import type { BackgroundJob } from "../api/types";
import { useApiQuery } from "./useApiQuery";

export function useBackgroundJob(jobId: string | null) {
  const query = useApiQuery<BackgroundJob | null>(
    () => jobId ? apiRequest(`/jobs/${jobId}`) : Promise.resolve(null),
    [jobId],
  );

  useEffect(() => {
    if (!jobId || !["queued", "running"].includes(query.data?.status ?? "")) return;
    const timer = window.setInterval(() => void query.refetch(), 1800);
    return () => window.clearInterval(timer);
  }, [jobId, query.data?.status, query.refetch]);

  return query;
}
