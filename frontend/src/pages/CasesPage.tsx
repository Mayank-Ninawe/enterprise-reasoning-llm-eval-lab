import { useMemo, useState } from "react";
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
import type { CaseStatus } from "../types";
import "./pages.css";

type SortKey = "date_desc" | "amount_desc" | "amount_asc" | "merchant_asc";

export function CasesPage() {
  const navigate = useNavigate();
  const { cases, settings, notify } = useAppContext();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"All" | CaseStatus>("All");
  const [categoryFilter, setCategoryFilter] = useState("All");
  const [sortBy, setSortBy] = useState<SortKey>("date_desc");

  const categories = useMemo(
    () => ["All", ...Array.from(new Set(cases.map((c) => c.category)))],
    [cases]
  );

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    const list = cases.filter((c) => {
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
  }, [cases, search, statusFilter, categoryFilter, sortBy]);

  const clearAll = () => {
    setSearch("");
    setStatusFilter("All");
    setCategoryFilter("All");
    setSortBy("date_desc");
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
            <Badge tone="demo">{cases.length} SAMPLE CASES</Badge>
          </div>
          <p className="rt-page-desc">
            Review reimbursement submissions and follow their evidence-backed decision status.
          </p>
        </div>

        <Button variant="primary" onClick={() => navigate("/analysis/new")}>
          <Plus size={16} /> New Analysis
        </Button>
      </section>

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
            onChange={setSearch}
            placeholder="Search ID, merchant, requester..."
            ariaLabel="Search cases"
          />

          <div className="rt-row" style={{ flexWrap: "wrap" }}>
            <select
              className="rt-select"
              aria-label="Filter by status"
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value as "All" | CaseStatus)}
              style={{ width: "170px", minHeight: "38px" }}
            >
              <option value="All">All statuses</option>
              <option value="Approved (Sample)">Approved (Sample)</option>
              <option value="Needs Review">Needs Review</option>
              <option value="In Progress">In Progress</option>
              <option value="Insufficient Evidence">Insufficient Evidence</option>
            </select>

            <select
              className="rt-select"
              aria-label="Filter by category"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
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
              onChange={(e) => setSortBy(e.target.value as SortKey)}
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
                  onClick={() => navigate(`/cases/${item.id}`)}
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
                        navigate(`/cases/${item.id}`);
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
              onClick={() => navigate(`/cases/${item.id}`)}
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

        {filtered.length === 0 && (
          <EmptyState
            icon={Search}
            title="No cases match your filters"
            description="Clear your search or filter selections, or create a new local demo analysis."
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
