import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "motion/react";
import { ArrowUpRight, Plus, Search } from "lucide-react";
import { useAppContext } from "../app/appContext";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState } from "../components/ui/EmptyState";
import { SearchInput } from "../components/ui/SearchInput";
import { StatusBadge } from "../components/ui/StatusBadge";
import { formatCurrency } from "../data/demoCases";
import { listCases } from "../services/api/cases";
import { getErrorMessage } from "../services/api/errors";
import type { ApiCase } from "../services/api/types";
import type { CaseRecord, CaseStatus } from "../types";
import "./pages.css";

type SortKey = "date_desc" | "amount_desc" | "amount_asc" | "merchant_asc";
const API_PAGE_SIZE = 20;

interface CaseRow {
  id: string;
  routeId: string;
  merchant: string;
  requester: string;
  category: string;
  submittedDate: string;
  submittedRelative: string;
  lastUpdated: string;
  amount: number;
  currency: "INR" | "USD" | "EUR";
  status: CaseStatus;
}

function fromApiCase(item: ApiCase): CaseRow {
  return {
    id: item.case_number,
    routeId: item.id,
    merchant: item.claim.merchant,
    requester: item.claim.requester_name,
    category: item.claim.category,
    submittedDate: item.created_at.slice(0, 10),
    submittedRelative: item.created_at.slice(0, 10),
    lastUpdated: item.updated_at.slice(0, 10),
    amount: Number(item.claim.amount),
    currency: item.claim.currency as CaseRow["currency"],
    status: item.status,
  };
}

function fromDemoCase(item: CaseRecord): CaseRow {
  return {
    id: item.id,
    routeId: item.id,
    merchant: item.merchant,
    requester: item.requester,
    category: item.category,
    submittedDate: item.submittedDate,
    submittedRelative: item.submittedRelative,
    lastUpdated: item.lastUpdated,
    amount: item.amount,
    currency: item.currency,
    status: item.status,
  };
}

export function CasesPage() {
  const navigate = useNavigate();
  const {
    cases,
    dataMode,
    settings,
    notify,
  } = useAppContext();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"All" | CaseStatus>("All");
  const [categoryFilter, setCategoryFilter] = useState("All");
  const [sortBy, setSortBy] = useState<SortKey>("date_desc");
  const [page, setPage] = useState(1);
  const [apiPageCases, setApiPageCases] = useState<ApiCase[]>([]);
  const [apiTotal, setApiTotal] = useState(0);
  const [apiPageLoading, setApiPageLoading] = useState(dataMode === "api");
  const [apiPageError, setApiPageError] = useState<string | null>(null);
  const [retryToken, setRetryToken] = useState(0);

  const apiSortBy =
    sortBy === "date_desc"
      ? "created_at"
      : sortBy === "merchant_asc"
        ? "merchant"
        : "amount";
  const apiSortDirection =
    sortBy === "amount_asc" || sortBy === "merchant_asc" ? "asc" : "desc";

  useEffect(() => {
    if (dataMode !== "api") return;
    const controller = new AbortController();
    listCases(
      {
        page,
        pageSize: API_PAGE_SIZE,
        search: search.trim() || undefined,
        status: statusFilter === "All" ? undefined : statusFilter as ApiCase["status"],
        category: categoryFilter,
        sortBy: apiSortBy,
        sortDirection: apiSortDirection,
      },
      controller.signal,
    )
      .then((result) => {
        setApiPageCases(result.data);
        setApiTotal(result.meta.total);
        setApiPageError(null);
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) setApiPageError(getErrorMessage(error));
      })
      .finally(() => {
        if (!controller.signal.aborted) setApiPageLoading(false);
      });
    return () => controller.abort();
  }, [apiSortBy, apiSortDirection, categoryFilter, dataMode, page, retryToken, search, statusFilter]);

  const caseRows = useMemo(
    () =>
      dataMode === "api"
        ? apiPageCases.map(fromApiCase)
        : cases.map(fromDemoCase),
    [apiPageCases, cases, dataMode]
  );

  const categories = useMemo(
    () => ["All", ...Array.from(new Set(caseRows.map((c) => c.category)))],
    [caseRows]
  );

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = caseRows.filter((c) => {
      const matchStatus = statusFilter === "All" || c.status === statusFilter;
      const matchCategory = categoryFilter === "All" || c.category === categoryFilter;
      const matchQuery = [c.id, c.merchant, c.requester, c.category, c.status]
        .join(" ")
        .toLowerCase()
        .includes(q);
      return matchStatus && matchCategory && matchQuery;
    });

    return [...list].sort((a, b) => {
      if (sortBy === "amount_desc") return b.amount - a.amount;
      if (sortBy === "amount_asc") return a.amount - b.amount;
      if (sortBy === "merchant_asc") return a.merchant.localeCompare(b.merchant);
      return b.submittedDate.localeCompare(a.submittedDate);
    });
  }, [caseRows, search, statusFilter, categoryFilter, sortBy]);

  const clearAll = () => {
    setApiPageLoading(dataMode === "api");
    setApiPageError(null);
    setSearch("");
    setStatusFilter("All");
    setCategoryFilter("All");
    setSortBy("date_desc");
    setPage(1);
    notify("Filters cleared.", "info");
  };

  return (
    <motion.div
      className="rt-stack-lg"
      initial={{ opacity: 0, y: 8 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.2 }}
    >
      <section className="rt-page-header" style={{ marginBottom: 0 }}>
        <div>
          <div className="rt-eyebrow">
            <span className="rt-eyebrow-line" aria-hidden="true" />
            CASE MANAGEMENT
          </div>
          <div className="rt-row" style={{ flexWrap: "wrap" }}>
            <h1 className="rt-page-title">Cases</h1>
            <Badge tone={dataMode === "api" ? "info" : "demo"}>
              {dataMode === "api" ? `${caseRows.length} LIVE CASES` : `${caseRows.length} SAMPLE CASES`}
            </Badge>
          </div>
          <p className="rt-page-desc">
            Review reimbursement submissions and follow their evidence-backed decision status.
          </p>
        </div>

        <Button variant="primary" onClick={() => navigate("/analysis/new")}>
          <Plus size={16} /> New Analysis
        </Button>
      </section>

      {dataMode === "api" && apiPageLoading && (
        <div role="status" className="rt-page-desc">Loading cases…</div>
      )}
      {dataMode === "api" && apiPageError && (
        <div role="alert" className="rt-card rt-row-between" style={{ borderColor: "var(--rt-error-border)" }}>
          <span>{apiPageError}</span>
          <Button size="sm" variant="secondary" onClick={() => setRetryToken((current) => current + 1)}>
            Retry
          </Button>
        </div>
      )}

      <Card padded={false} style={{ overflow: "hidden" }}>
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: "12px",
            padding: "16px 20px",
            borderBottom: "1px solid var(--rt-border-subtle)",
            flexWrap: "wrap",
          }}
        >
          <SearchInput
            value={search}
            onChange={(value) => {
              setApiPageLoading(dataMode === "api");
              setApiPageError(null);
              setSearch(value);
              setPage(1);
            }}
            placeholder="Search ID, merchant, requester..."
            ariaLabel="Search cases"
          />

          <div className="rt-row" style={{ flexWrap: "wrap" }}>
            <select
              className="rt-select"
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => {
                setApiPageLoading(dataMode === "api");
                setApiPageError(null);
                setStatusFilter(e.target.value as "All" | CaseStatus);
                setPage(1);
              }}
              style={{ width: "170px", minHeight: "38px" }}
            >
              <option value="All">All statuses</option>
              {dataMode === "api" ? (
                <>
                  <option value="draft">Draft</option>
                  <option value="submitted">Submitted</option>
                  <option value="awaiting_analysis">Awaiting analysis</option>
                </>
              ) : (
                <>
                  <option value="Approved (Sample)">Approved (Sample)</option>
                  <option value="Needs Review">Needs Review</option>
                  <option value="In Progress">In Progress</option>
                  <option value="Insufficient Evidence">Insufficient Evidence</option>
                </>
              )}
            </select>

            <select
              className="rt-select"
              aria-label="Filter by category"
              value={categoryFilter}
              onChange={(e) => {
                setApiPageLoading(dataMode === "api");
                setApiPageError(null);
                setCategoryFilter(e.target.value);
                setPage(1);
              }}
              style={{ width: "190px", minHeight: "38px" }}
            >
              {categories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat === "All" ? "All categories" : cat}
                </option>
              ))}
            </select>

            <select
              className="rt-select"
              aria-label="Sort cases"
              value={sortBy}
              onChange={(e) => {
                setApiPageLoading(dataMode === "api");
                setApiPageError(null);
                setSortBy(e.target.value as SortKey);
                setPage(1);
              }}
              style={{ width: "175px", minHeight: "38px" }}
            >
              <option value="date_desc">Newest first</option>
              <option value="amount_desc">Amount: High to low</option>
              <option value="amount_asc">Amount: Low to high</option>
              <option value="merchant_asc">Merchant: A–Z</option>
            </select>
          </div>
        </div>

        <div className="rt-table-scroll rt-desktop-table">
          <table className={`rt-table ${settings.compactTables ? "compact" : ""}`}>
            <thead>
              <tr>
                <th>Case ID</th>
                <th>Merchant</th>
                <th>Requester</th>
                <th>Category</th>
                <th>Amount</th>
                <th>Submitted</th>
                <th>Status</th>
                <th>Last Updated</th>
                <th aria-label="Open" />
              </tr>
            </thead>
            <tbody>
              {filtered.map((item) => (
                <tr
                  key={item.id}
                  className="clickable"
                  onClick={() => navigate(`/cases/${item.routeId}`)}
                >
                  <td className="rt-mono" style={{ fontWeight: 600, color: "var(--rt-text-primary)" }}>
                    {item.id}
                  </td>
                  <td style={{ fontWeight: 600, color: "var(--rt-text-primary)" }}>
                    {item.merchant}
                  </td>
                  <td>{item.requester}</td>
                  <td>{item.category}</td>
                  <td className="rt-tabular" style={{ fontWeight: 600 }}>
                    {formatCurrency(item.amount, item.currency)}
                  </td>
                  <td>{item.submittedDate}</td>
                  <td>
                    <StatusBadge status={item.status} />
                  </td>
                  <td>{item.lastUpdated}</td>
                  <td style={{ textAlign: "right" }}>
                    <button
                      type="button"
                      className="rt-icon-btn"
                      aria-label={`Open ${item.id}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        navigate(`/cases/${item.routeId}`);
                      }}
                    >
                      <ArrowUpRight size={16} />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="rt-mobile-cards" style={{ padding: "16px" }}>
          {filtered.map((item) => (
            <Card
              key={item.id}
              interactive
              onClick={() => navigate(`/cases/${item.routeId}`)}
              style={{ cursor: "pointer" }}
            >
              <div className="rt-row-between">
                <span className="rt-mono" style={{ fontSize: "var(--rt-text-meta)", fontWeight: 700 }}>
                  {item.id}
                </span>
                <StatusBadge status={item.status} />
              </div>
              <div style={{ marginTop: "6px", fontWeight: 700, fontSize: "var(--rt-text-base)" }}>
                {item.merchant}
              </div>
              <div style={{ fontSize: "var(--rt-text-meta)", color: "var(--rt-text-muted)" }}>
                {item.requester} · {item.category}
              </div>
              <div className="rt-row-between" style={{ marginTop: "10px" }}>
                <strong className="rt-tabular">{formatCurrency(item.amount, item.currency)}</strong>
                <span style={{ fontSize: "var(--rt-text-meta)", color: "var(--rt-text-muted)" }}>
                  {item.submittedDate}
                </span>
              </div>
            </Card>
          ))}
        </div>

        {dataMode === "api" && apiTotal > API_PAGE_SIZE && (
          <div className="rt-row-between" style={{ padding: "12px 20px", borderTop: "1px solid var(--rt-border-subtle)" }}>
            <Button size="sm" variant="secondary" disabled={page <= 1 || apiPageLoading} onClick={() => { setApiPageLoading(true); setPage((current) => Math.max(1, current - 1)); }}>
              Previous
            </Button>
            <span className="rt-page-desc">Page {page} of {Math.ceil(apiTotal / API_PAGE_SIZE)} · {apiTotal} cases</span>
            <Button size="sm" variant="secondary" disabled={page >= Math.ceil(apiTotal / API_PAGE_SIZE) || apiPageLoading} onClick={() => { setApiPageLoading(true); setPage((current) => current + 1); }}>
              Next
            </Button>
          </div>
        )}

        {filtered.length === 0 && (
          <EmptyState
            icon={Search}
            title="No cases match your filters"
            description={dataMode === "api" ? "No persisted cases match these filters." : "Clear your search or filter selections, or create a new local demo analysis."}
            action={
              <div className="rt-row">
                <Button size="sm" variant="secondary" onClick={clearAll}>
                  Clear filters
                </Button>
                <Button size="sm" variant="primary" onClick={() => navigate("/analysis/new")}>
                  New Analysis
                </Button>
              </div>
            }
          />
        )}
      </Card>
    </motion.div>
  );
}
