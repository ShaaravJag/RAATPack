import { useCallback, useEffect, useState } from "react";

/** Load something when a page opens. `again` reloads it, and `problem` says why it could not be loaded. */
export default function useLoad<T>(ask: () => Promise<T>, key: string) {
  const [state, setState] = useState<{ key: string; data?: T; problem?: string }>({ key });
  const again = useCallback(() =>
    ask().then(data => setState({ key, data }), err => setState({ key, problem: err.message })),
  // eslint-disable-next-line react-hooks/exhaustive-deps
  [key]);
  useEffect(() => { again(); }, [again]);
  return { ...(state.key === key ? state : { data: undefined, problem: undefined }), again };
}
