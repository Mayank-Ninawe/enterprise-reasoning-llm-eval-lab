import { createBrowserRouter } from "react-router-dom";
import { AppShell } from "../components/layout/AppShell";

import {
  CaseDetailRoute,
  CasesRoute,
  EvaluationLabRoute,
  ModelsRoute,
  NewAnalysisRoute,
  NotFoundRoute,
  OverviewRoute,
  PoliciesRoute,
  SettingsRoute,
} from "./routePages";

export const router = createBrowserRouter([
  {
    path: "/",
    element: <AppShell />,
    children: [
      { index: true, element: <OverviewRoute /> },
      { path: "analysis/new", element: <NewAnalysisRoute /> },
      { path: "cases", element: <CasesRoute /> },
      { path: "cases/:caseId", element: <CaseDetailRoute /> },
      { path: "policies", element: <PoliciesRoute /> },
      { path: "evaluation", element: <EvaluationLabRoute /> },
      { path: "models", element: <ModelsRoute /> },
      { path: "settings", element: <SettingsRoute /> },
      { path: "*", element: <NotFoundRoute /> },
    ],
  },
]);
