import { useCallback, useEffect, useState } from "react";

import { apiRequest, errorMessage, type Scan } from "../api";
import { displayDate, shortId } from "../theme";

// The signed-in user's scans, used by the pages that let a scan be picked.
export function useScanList(token: string | null) {
  const [scans, setScans] = useState<Scan[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  // State is only written from promise callbacks, so calling this from an
  // effect never causes an extra render before the request has answered.
  const reload = useCallback(
    () =>
      apiRequest<Scan[]>(token, "/scans/")
        .then((rows) => {
          setScans(rows);
          setError("");
        })
        .catch((err: unknown) => {
          setError(errorMessage(err, "Could not load scans."));
        })
        .finally(() => {
          setLoading(false);
        }),
    [token],
  );

  useEffect(() => {
    void reload();
  }, [reload]);

  return { scans, error, loading, reload };
}

export function scanLabel(scan: Scan) {
  return `#${shortId(scan.id)} · ${scan.target} · ${displayDate(scan.created_at)}`;
}
