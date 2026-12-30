import { useEffect, useState } from "react";
import { api, type System } from "./api";

/** The live numbers of the system, for as long as somebody looks at them. */
export function useSystem(on = true): System | null {
  const [now, setNow] = useState<System | null>(null);
  useEffect(() => {
    if (!on) return;
    let stop = false, timer = 0;
    const load = async () => {
      if (!document.hidden) await api.system().then((s) => { if (!stop) setNow(s); }, () => {});
      if (!stop) timer = window.setTimeout(load, 2500);
    };
    void load();
    return () => { stop = true; clearTimeout(timer); };
  }, [on]);
  return now;
}
