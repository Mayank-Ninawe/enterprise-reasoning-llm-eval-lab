import { Link, useLocation } from "react-router-dom";
import "./layout.css";

const ROUTE_LABELS: Record<string, string> = {
  "": "Overview",
  analysis: "Analysis",
  new: "New Analysis",
  cases: "Cases",
  policies: "Policies",
  evaluation: "Evaluation Lab",
  models: "Models",
  settings: "Settings",
};

export function Breadcrumbs() {
  const { pathname } = useLocation();
  const segments = pathname.split("/").filter(Boolean);

  const crumbs: { label: string; to: string }[] = [{ label: "Workspace", to: "/" }];

  if (segments.length === 0) {
    crumbs.push({ label: "Overview", to: "/" });
  } else {
    let acc = "";
    segments.forEach((seg) => {
      acc += `/${seg}`;
      if (seg === "analysis") {
        return;
      }
      const label = ROUTE_LABELS[seg] ?? decodeURIComponent(seg);
      crumbs.push({ label, to: acc });
    });
  }

  return (
    <nav className="rt-breadcrumbs" aria-label="Breadcrumb">
      {crumbs.map((crumb, index) => {
        const isLast = index === crumbs.length - 1;
        return (
          <span key={`${crumb.to}-${crumb.label}`} style={{ display: "inline-flex", alignItems: "center", gap: "8px" }}>
            {index > 0 && <span aria-hidden="true">/</span>}
            {isLast ? <strong>{crumb.label}</strong> : <Link to={crumb.to}>{crumb.label}</Link>}
          </span>
        );
      })}
    </nav>
  );
}
