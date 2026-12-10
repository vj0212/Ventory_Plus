import { lazy, Suspense } from "react";
import { Routes, Route } from "react-router-dom";
import AppShell from "@/components/AppShell";
import { StoreProvider } from "@/lib/store-context";

const CommandCenter = lazy(() => import("@/pages/CommandCenter"));
const DigitalMenu = lazy(() => import("@/pages/DigitalMenu"));
const Impact = lazy(() => import("@/pages/Impact"));
const Inventory = lazy(() => import("@/pages/Inventory"));
const Pipeline = lazy(() => import("@/pages/Pipeline"));
const Planner = lazy(() => import("@/pages/Planner"));
const Stores = lazy(() => import("@/pages/Stores"));

// One <Route> per page in src/pages; BrowserRouter already wraps this in main.tsx.
export default function App() {
  return (
    <StoreProvider>
      <Suspense fallback={<p role="status" className="p-4">Loading dashboard…</p>}>
        <Routes>
          <Route element={<AppShell />}>
            <Route path="/" element={<CommandCenter />} />
            <Route path="/inventory" element={<Inventory />} />
            <Route path="/menu" element={<DigitalMenu />} />
            <Route path="/pipeline" element={<Pipeline />} />
            <Route path="/impact" element={<Impact />} />
            <Route path="/stores" element={<Stores />} />
            <Route path="/planner" element={<Planner />} />
            <Route path="*" element={<CommandCenter />} />
          </Route>
        </Routes>
      </Suspense>
    </StoreProvider>
  );
}
