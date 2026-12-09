import { createContext, useContext } from "react";
import type {
  CaseRecord,
  NotificationRecord,
  PolicyRecord,
  ToastMessage,
  ToastTone,
  WorkspaceSettings,
} from "../types";
import type { ApiCase, ApiOverview, ApiPolicy } from "../services/api/types";

export type AppDataMode = "demo" | "api";

export const DEFAULT_SETTINGS: WorkspaceSettings = {
  workspaceName: "Northstar Labs",
  defaultCurrency: "INR",
  compactTables: false,
  showIllustrativeBadges: true,
  prefer2DConstellation: false,
  notifyOnDemoCreation: true,
  notifyOnPolicyUpdates: true,
  localPersistenceEnabled: true,
};

export interface AppContextValue {
  dataMode: AppDataMode;
  apiCases: ApiCase[];
  apiPolicies: ApiPolicy[];
  apiOverview: ApiOverview | null;
  apiLoading: boolean;
  apiError: string | null;
  refreshApiData: () => Promise<void>;
  cases: CaseRecord[];
  addDemoCase: (newCase: CaseRecord) => void;
  policies: PolicyRecord[];
  addDemoPolicy: (newPolicy: PolicyRecord) => void;
  notifications: NotificationRecord[];
  markNotificationRead: (id: string) => void;
  markAllNotificationsRead: () => void;
  settings: WorkspaceSettings;
  updateSettings: (patch: Partial<WorkspaceSettings>) => void;
  resetSettings: () => void;
  globalSearch: string;
  setGlobalSearch: (query: string) => void;
  toasts: ToastMessage[];
  notify: (message: string, tone?: ToastTone) => void;
  dismissToast: (id: string) => void;
}

export const AppContext = createContext<AppContextValue | null>(null);

export function useAppContext(): AppContextValue {
  const ctx = useContext(AppContext);
  if (!ctx) {
    throw new Error("useAppContext must be used inside AppProviders");
  }
  return ctx;
}
