import { useCallback, useEffect, useRef, useState } from "react";

/** Load something when a page opens. `again` reloads it, `set` puts a newer answer in its place, and `problem` says why it could not be loaded.
 *  Answers can arrive in another order than they were asked for. Only the newest one counts, so an older one never replaces it. */
export default function useLoad<T>(ask: () => Promise<T>, key: string) {
  const [state, setState] = useState<{ key: string; data?: T; problem?: string }>({ key });
  const now = useRef({ ask, key }), newest = useRef(0);
  now.current = { ask, key };
  const again = useCallback(async () => {
    const { ask, key } = now.current, mine = ++newest.current;
    const answer = await ask().then(data => ({ key, data }), err => ({ key, problem: err.message as string }));
    if (mine === newest.current) setState(answer);
  }, []);
  useEffect(() => { again(); }, [again, key]);
  const set = (data: T) => { if (key === now.current.key) { newest.current++; setState({ key, data }); } };
  return { ...(state.key === key ? state : { data: undefined, problem: undefined }), again, set };
}
