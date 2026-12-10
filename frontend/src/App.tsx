import { Routes, Route } from "react-router-dom";
import AppShell from "@/components/AppShell";
import CommandCenter from "@/pages/CommandCenter";
import DigitalMenu from "@/pages/DigitalMenu";
import Impact from "@/pages/Impact";
import Inventory from "@/pages/Inventory";
import Pipeline from "@/pages/Pipeline";
import Planner from "@/pages/Planner";
import Stores from "@/pages/Stores";
import { StoreProvider } from "@/lib/store-context";

// One <Route> per page in src/pages; BrowserRouter already wraps this in main.tsx.
export default function App() {
  return (
    <StoreProvider>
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
    </StoreProvider>
  );
}
