import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { ApiError, apiGet, apiPost } from "@/lib/api";
import { useStoreId } from "@/lib/store-context";
import type {
  ActionResult,
  AlertStatus,
  DrillInput,
  EmailLogEntry,
  PlanInput,
  StorePlan,
  ShiftReport,
  StoreSummary,
  WhatIfInput,
  WhatIfResult,
  Impact,
  IngredientForecast,
  ForecastModel,
  InjectKind,
  MaintenanceResult,
  ModelReport,
  ModelRun,
  Platform,
  QueryResult,
  Snapshot,
} from "@/lib/types";

const POLL_MS = 1200;

export function useSnapshot() {
  const store = useStoreId();
  return useQuery({
    queryKey: ["snapshot", store],
    queryFn: () => apiGet<Snapshot>(`/snapshot?store=${store}`),
    refetchInterval: POLL_MS,
    retry: 1,
  });
}

export function useImpact() {
  const store = useStoreId();
  return useQuery({ queryKey: ["impact", store], queryFn: () => apiGet<Impact>(`/impact?store=${store}`), refetchInterval: 3000 });
}

export function useModelReport() {
  const store = useStoreId();
  return useQuery({ queryKey: ["model", store], queryFn: () => apiGet<ModelReport>(`/model?store=${store}`), refetchInterval: 2500 });
}

export function usePlatform() {
  const store = useStoreId();
  return useQuery({
    queryKey: ["platform", store],
    queryFn: () => apiGet<Platform>(`/platform?store=${store}`),
    refetchInterval: 4000,
    retry: 1,
  });
}

export const useStores = () =>
  useQuery({ queryKey: ["stores"], queryFn: () => apiGet<StoreSummary[]>("/stores"), refetchInterval: 2500 });

export const useAlerts = () =>
  useQuery({ queryKey: ["alerts"], queryFn: () => apiGet<AlertStatus>("/alerts"), refetchInterval: 3000 });

export function useDrill() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: DrillInput) => apiPost<ActionResult>("/alerts/drill", body),
    onSuccess: (r) => {
      toast.warning("Drill anomaly injected", { description: r.message });
      qc.invalidateQueries({ queryKey: ["alerts"] });
      qc.invalidateQueries({ queryKey: ["snapshot"] });
    },
    onError: (e) => toast.error(errMessage(e)),
  });
}

export const usePlan = (store: string) =>
  useQuery({ queryKey: ["plan", store], queryFn: () => apiGet<StorePlan>(`/plan?store=${store}`) });

export function usePlanActions(store: string) {
  const qc = useQueryClient();
  const done = (msg: string) => () => {
    toast.success(msg);
    qc.invalidateQueries({ queryKey: ["plan", store] });
    qc.invalidateQueries({ queryKey: ["stores"] });
    qc.invalidateQueries({ queryKey: ["snapshot"] });
  };
  const apply = useMutation({
    mutationFn: (body: PlanInput) => apiPost<StorePlan>("/plan/apply", body),
    onSuccess: done("Plan applied: the store now orders to these stock levels"),
    onError: (e) => toast.error(errMessage(e)),
  });
  const revert = useMutation({
    mutationFn: () => apiPost<StorePlan>(`/plan/revert?store=${store}`),
    onSuccess: done("Reverted to the store's default stock levels"),
    onError: (e) => toast.error(errMessage(e)),
  });
  return { apply, revert };
}

export function useShiftReport(enabled: boolean) {
  const store = useStoreId();
  return useQuery({
    queryKey: ["shift-report", store],
    queryFn: () => apiGet<ShiftReport>(`/report/shift?store=${store}`),
    enabled,
    refetchInterval: enabled ? 4000 : false,
  });
}

export function useEmailReport() {
  const store = useStoreId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiPost<EmailLogEntry>(`/report/shift/email?store=${store}`),
    onSuccess: () => {
      toast.success("Shift report emailed to the kitchen manager");
      qc.invalidateQueries({ queryKey: ["alerts"] });
    },
    onError: (e) => toast.error(errMessage(e)),
  });
}

export function useTestEmail() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => apiPost<EmailLogEntry>("/alerts/test"),
    onSuccess: () => {
      toast.success("Test email sent", { description: "Check your inbox, spam folder, or the local outbox." });
      qc.invalidateQueries({ queryKey: ["alerts"] });
    },
    onError: (e) => toast.error(errMessage(e)),
  });
}

export function useSetManagerEmail() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (email: string) => apiPost<ActionResult>("/alerts/recipient", { email }),
    onSuccess: (r) => {
      toast.success(r.message);
      qc.invalidateQueries({ queryKey: ["alerts"] });
    },
    onError: (e) => toast.error(errMessage(e)),
  });
}

export function useSelectForecastModel() {
  const store = useStoreId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (model: ForecastModel) => apiPost("/model/select?store=" + store, { forecast_model: model }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["forecast", store] });
      qc.invalidateQueries({ queryKey: ["snapshot", store] });
    },
    onError: (e) => toast.error(errMessage(e)),
  });
}

export function useWhatIf() {
  return useMutation({
    mutationFn: (body: WhatIfInput) => apiPost<WhatIfResult>("/whatif", body),
    onError: (e) => toast.error(errMessage(e)),
  });
}

export function useForecast(ingredientId: string) {
  const store = useStoreId();
  return useQuery({
    queryKey: ["forecast", store, ingredientId],
    queryFn: () => apiGet<IngredientForecast>(`/forecast/${ingredientId}?store=${store}`),
    refetchInterval: 3000,
    enabled: Boolean(ingredientId),
  });
}

function errMessage(e: unknown): string {
  if (e instanceof ApiError && e.body && typeof e.body === "object" && "detail" in e.body) {
    const d = (e.body as { detail: unknown }).detail;
    return typeof d === "string" ? d : "Request rejected";
  }
  return "Backend unreachable";
}

export function useSimControl() {
  const qc = useQueryClient();
  const store = useStoreId();
  return useMutation({
    mutationFn: (body: { action: "pause" | "resume" | "speed" | "reset"; speed?: number }) =>
      apiPost<ActionResult>(`/sim/control?store=${store}`, body),
    onSuccess: (r) => {
      toast.success(r.message);
      qc.invalidateQueries({ queryKey: ["snapshot"] });
      qc.invalidateQueries({ queryKey: ["impact"] });
      qc.invalidateQueries({ queryKey: ["model"] });
    },
    onError: (e) => toast.error(errMessage(e)),
  });
}

export function useInject() {
  const qc = useQueryClient();
  const store = useStoreId();
  return useMutation({
    mutationFn: (body: { kind: InjectKind; ingredient_id?: string }) => apiPost<ActionResult>(`/sim/inject?store=${store}`, body),
    onSuccess: (r) => {
      toast.warning("Anomaly injected into the stream", { description: r.message });
      qc.invalidateQueries({ queryKey: ["snapshot"] });
    },
    onError: (e) => toast.error(errMessage(e)),
  });
}

export function useRetrain() {
  const qc = useQueryClient();
  const store = useStoreId();
  return useMutation({
    mutationFn: () => apiPost<ModelRun>(`/model/retrain?store=${store}`),
    onSuccess: (r) => {
      toast.success(`Model v${r.version} deployed`, {
        description: `WAPE ${(r.wape * 100).toFixed(1)}% · ${r.train_rows.toLocaleString()} rows · ${r.train_seconds}s`,
      });
      qc.invalidateQueries({ queryKey: ["model"] });
      qc.invalidateQueries({ queryKey: ["snapshot"] });
    },
    onError: (e) => toast.error(errMessage(e)),
  });
}

export function useLakehouseQuery() {
  const store = useStoreId();
  return useMutation({
    mutationFn: (sql: string) => apiPost<QueryResult>(`/lakehouse/query?store=${store}`, { sql }),
    onError: (e) => toast.error(errMessage(e)),
  });
}

export function useLakehouseMaintenance() {
  const store = useStoreId();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (retentionMinutes: number) =>
      apiPost<MaintenanceResult>(`/lakehouse/maintenance?store=${store}`, { retention_minutes: retentionMinutes }),
    onSuccess: (r) => {
      toast.success(`Lakehouse maintenance expired ${r.expired_snapshots} snapshot(s)`);
      qc.invalidateQueries({ queryKey: ["model"] });
    },
    onError: (e) => toast.error(errMessage(e)),
  });
}
