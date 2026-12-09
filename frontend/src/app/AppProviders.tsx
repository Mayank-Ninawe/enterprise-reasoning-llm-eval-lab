import { useMemo, useState, type ReactNode } from "react";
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
import { AppContext, DEFAULT_SETTINGS, type AppContextValue } from "./appContext";

export function AppProviders({ children }: { children: ReactNode }) {
  const [userCases, setUserCases] = useLocalStorage<CaseRecord[]>(
    "ruletrace_demo_cases_v1",
    []
  );
  const [userPolicies, setUserPolicies] = useLocalStorage<PolicyRecord[]>(
    "ruletrace_demo_policies_v1",
    []
  );
  const [settings, setSettings] = useLocalStorage<WorkspaceSettings>(
    "ruletrace_settings_v1",
    DEFAULT_SETTINGS
  );
  const [notifications, setNotifications] = useState<NotificationRecord[]>(
    DEMO_NOTIFICATIONS
  );
  const [globalSearch, setGlobalSearch] = useState("");
  const { toasts, notify, dismissToast } = useToast();

  const cases = useMemo(() => [...userCases, ...DEMO_CASES], [userCases]);
  const policies = useMemo(() => [...userPolicies, ...DEMO_POLICIES], [userPolicies]);

  const addDemoCase = (newCase: CaseRecord) => {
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
      prev.map((item) => (item.id === id ? { ...item, read: true } : item))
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
