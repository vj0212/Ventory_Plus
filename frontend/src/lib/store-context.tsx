import { createContext, useContext, useState, type ReactNode } from "react";

export const STORE_OPTIONS = [
  { id: "downtown", name: "Downtown Loop" },
  { id: "airport", name: "Airport Terminal B" },
  { id: "suburb", name: "Lakeside Suburb" },
];

interface StoreCtx {
  store: string;
  setStore: (id: string) => void;
}

const Ctx = createContext<StoreCtx>({ store: "downtown", setStore: () => {} });

export function StoreProvider({ children }: { children: ReactNode }) {
  const [store, setStoreState] = useState(() => localStorage.getItem("ventory-store") || "downtown");
  const setStore = (id: string) => {
    localStorage.setItem("ventory-store", id);
    setStoreState(id);
  };
  return <Ctx.Provider value={{ store, setStore }}>{children}</Ctx.Provider>;
}

export const useStoreCtx = () => useContext(Ctx);
export const useStoreId = () => useContext(Ctx).store;
