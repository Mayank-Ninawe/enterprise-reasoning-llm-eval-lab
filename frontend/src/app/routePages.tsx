import { lazy, Suspense } from "react";

const OverviewPage = lazy(() =>
  import("../pages/OverviewPage").then((module) => ({
    default: module.OverviewPage,
  }))
);

const NewAnalysisPage = lazy(() =>
  import("../pages/NewAnalysisPage").then((module) => ({
    default: module.NewAnalysisPage,
  }))
);

const CasesPage = lazy(() =>
  import("../pages/CasesPage").then((module) => ({
    default: module.CasesPage,
  }))
);

const CaseDetailPage = lazy(() =>
  import("../pages/CaseDetailPage").then((module) => ({
    default: module.CaseDetailPage,
  }))
);

const PoliciesPage = lazy(() =>
  import("../pages/PoliciesPage").then((module) => ({
    default: module.PoliciesPage,
  }))
);

const EvaluationLabPage = lazy(() =>
  import("../pages/EvaluationLabPage").then((module) => ({
    default: module.EvaluationLabPage,
  }))
);

const ModelsPage = lazy(() =>
  import("../pages/ModelsPage").then((module) => ({
    default: module.ModelsPage,
  }))
);

const SettingsPage = lazy(() =>
  import("../pages/SettingsPage").then((module) => ({
    default: module.SettingsPage,
  }))
);

const NotFoundPage = lazy(() =>
  import("../pages/NotFoundPage").then((module) => ({
    default: module.NotFoundPage,
  }))
);

function RouteLoadingFallback() {
  return (
    <div
      role="status"
      aria-live="polite"
      style={{
        minHeight: "45vh",
        display: "grid",
        placeItems: "center",
        color: "#657369",
        fontSize: "14px",
      }}
    >
      Loading workspace...
    </div>
  );
}

export function OverviewRoute() {
  return <Suspense fallback={<RouteLoadingFallback />}><OverviewPage /></Suspense>;
}

export function NewAnalysisRoute() {
  return <Suspense fallback={<RouteLoadingFallback />}><NewAnalysisPage /></Suspense>;
}

export function CasesRoute() {
  return <Suspense fallback={<RouteLoadingFallback />}><CasesPage /></Suspense>;
}

export function CaseDetailRoute() {
  return <Suspense fallback={<RouteLoadingFallback />}><CaseDetailPage /></Suspense>;
}

export function PoliciesRoute() {
  return <Suspense fallback={<RouteLoadingFallback />}><PoliciesPage /></Suspense>;
}

export function EvaluationLabRoute() {
  return <Suspense fallback={<RouteLoadingFallback />}><EvaluationLabPage /></Suspense>;
}

export function ModelsRoute() {
  return <Suspense fallback={<RouteLoadingFallback />}><ModelsPage /></Suspense>;
}

export function SettingsRoute() {
  return <Suspense fallback={<RouteLoadingFallback />}><SettingsPage /></Suspense>;
}

export function NotFoundRoute() {
  return <Suspense fallback={<RouteLoadingFallback />}><NotFoundPage /></Suspense>;
}
