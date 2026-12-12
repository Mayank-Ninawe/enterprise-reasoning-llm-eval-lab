import { useEffect, useMemo, useState, type ReactNode } from "react";
import { DEMO_CASES } from "../data/demoCases";
import { DEMO_NOTIFICATIONS } from "../data/demoNotifications";
import { DEMO_POLICIES } from "../data/demoPolicies";
import { useLocalStorage } from "../hooks/useLocalStorage";
import { useToast } from "../hooks/useToast";
import type {
  CaseRecord,
  NotificationRecord,
  PolicyRecord,
  WorkspaceSettings,
} from "../types";
import { DATA_MODE } from "../services/api/client";
import { listCases } from "../services/api/cases";
import { listPolicies } from "../services/api/policies";
import { getOverview } from "../services/api/overview";
import { getErrorMessage } from "../services/api/errors";
import type { ApiCase, ApiOverview, ApiPolicy } from "../services/api/types";
import { AppContext, DEFAULT_SETTINGS, type AppContextValue } from "./appContext";
import { useAuth } from "../auth/useAuth";

async function loadApiWorkspace(signal?: AbortSignal) {
  const [casePage, policies, overview] = await Promise.all([
    listCases({}, signal),
    listPolicies(signal),
    getOverview(signal),
  ]);
  return { cases: casePage.data, policies, overview };
}

export function AppProviders({ children }: { children: ReactNode }) {
  const [userCases, setUserCases] = useLocalStorage<CaseRecord[]>(
    "ruletrace_demo_cases_v1",
    [],
  );
  const [userPolicies, setUserPolicies] = useLocalStorage<PolicyRecord[]>(
    "ruletrace_demo_policies_v1",
    [],
  );
  const [settings, setSettings] = useLocalStorage<WorkspaceSettings>(
    "ruletrace_settings_v1",
    DEFAULT_SETTINGS,
  );
  const [notifications, setNotifications] = useState<NotificationRecord[]>(
    () => (DATA_MODE === "demo" ? DEMO_NOTIFICATIONS : []),
  );
  const [globalSearch, setGlobalSearch] = useState("");
  const [apiCases, setApiCases] = useState<ApiCase[]>([]);
  const [apiPolicies, setApiPolicies] = useState<ApiPolicy[]>([]);
  const [apiOverview, setApiOverview] = useState<ApiOverview | null>(null);
  const [apiLoading, setApiLoading] = useState(DATA_MODE === "api");
  const [apiError, setApiError] = useState<string | null>(null);
  const { toasts, notify, dismissToast } = useToast();
  const { user: authUser, loading: authLoading } = useAuth();

  useEffect(() => {
    if (DATA_MODE !== "api" || authLoading || !authUser) return;

    const controller = new AbortController();

    loadApiWorkspace(controller.signal)
      .then((result) => {
        setApiCases(result.cases);
        setApiPolicies(result.policies);
        setApiOverview(result.overview);
        setApiError(null);
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setApiError(getErrorMessage(error));
      })
      .finally(() => {
        if (!controller.signal.aborted) setApiLoading(false);
      });

    return () => controller.abort();
  }, [authUser, authLoading]);

  const refreshApiData = async () => {
    if (DATA_MODE !== "api" || !authUser) return;

    setApiLoading(true);
    setApiError(null);

    try {
      const result = await loadApiWorkspace();
      setApiCases(result.cases);
      setApiPolicies(result.policies);
      setApiOverview(result.overview);
    } catch (error) {
      setApiError(getErrorMessage(error));
    } finally {
      setApiLoading(false);
    }
  };

  const cases = useMemo(
    () => DATA_MODE === "demo" ? [...userCases, ...DEMO_CASES] : [],
    [userCases],
  );
  const policies = useMemo(
    () => DATA_MODE === "demo" ? [...userPolicies, ...DEMO_POLICIES] : [],
    [userPolicies],
  );

  const addDemoCase = (newCase: CaseRecord) => {
    if (DATA_MODE !== "demo") return;

    setUserCases((prev) => [newCase, ...prev]);

    if (settings.notifyOnDemoCreation) {
      setNotifications((prev) => [
        {
          id: `notif-${Date.now()}`,
          title: `Local demo case ${newCase.id} created`,
          description: `${newCase.merchant} (${newCase.category}) staged in local demo workspace.`,
          timestampLabel: "Demo",
          read: false,
          targetRoute: `/cases/${newCase.id}`,
        },
        ...prev,
      ]);
    }
  };

  const addDemoPolicy = (newPolicy: PolicyRecord) => {
    if (DATA_MODE !== "demo") return;

    setUserPolicies((prev) => [newPolicy, ...prev]);

    if (settings.notifyOnPolicyUpdates) {
      setNotifications((prev) => [
        {
          id: `notif-${Date.now()}`,
          title: `Demo policy "${newPolicy.name}" added`,
          description: "Stored locally for demonstration only.",
          timestampLabel: "Demo",
          read: false,
          targetRoute: "/policies",
        },
        ...prev,
      ]);
    }
  };

  const markNotificationRead = (id: string) => {
    setNotifications((prev) =>
      prev.map((item) => (item.id === id ? { ...item, read: true } : item)),
    );
  };

  const markAllNotificationsRead = () => {
    setNotifications((prev) => prev.map((item) => ({ ...item, read: true })));
  };

  const updateSettings = (patch: Partial<WorkspaceSettings>) => {
    setSettings((prev) => ({ ...prev, ...patch }));
  };

  const resetSettings = () => {
    setSettings(DEFAULT_SETTINGS);
    setUserCases([]);
    setUserPolicies([]);
    notify("Demo preferences and local demo records reset.", "info");
  };

  const value: AppContextValue = {
    dataMode: DATA_MODE,
    apiCases: DATA_MODE === "api" && authUser ? apiCases : [],
    apiPolicies: DATA_MODE === "api" && authUser ? apiPolicies : [],
    apiOverview: DATA_MODE === "api" && authUser ? apiOverview : null,
    apiLoading: DATA_MODE === "api" && (authLoading || (Boolean(authUser) && apiLoading)),
    apiError: authUser ? apiError : null,
    refreshApiData,
    cases,
    addDemoCase,
    policies,
    addDemoPolicy,
    notifications,
    markNotificationRead,
    markAllNotificationsRead,
    settings,
    updateSettings,
    resetSettings,
    globalSearch,
    setGlobalSearch,
    toasts,
    notify,
    dismissToast,
  };

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}
