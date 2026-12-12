import { useMemo, useState } from "react";
import { motion } from "motion/react";
import { FileCheck2, History, Plus, ShieldCheck } from "lucide-react";
import { useAppContext } from "../app/appContext";
import { Badge } from "../components/ui/Badge";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState } from "../components/ui/EmptyState";
import { Modal } from "../components/ui/Modal";
import { SearchInput } from "../components/ui/SearchInput";
import {
  createCanonicalAstRule,
  createPolicy,
  createPolicyVersion,
  transitionPolicyLifecycle,
  updatePolicy,
  validateCanonicalAst,
} from "../services/api/policies";
import { getErrorMessage } from "../services/api/errors";
import type { PolicyRecord } from "../types";
import "./pages.css";

function DemoPoliciesPage() {
  const { policies, addDemoPolicy, notify } = useAppContext();
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("All");
  const [selectedId, setSelectedId] = useState<string>(policies[0]?.id ?? "");
  const [modalOpen, setModalOpen] = useState(false);

  const [newName, setNewName] = useState("");
  const [newCategory, setNewCategory] = useState("Software & SaaS");
  const [newLimit, setNewLimit] = useState("25000");

  const categories = useMemo(
    () => ["All", ...Array.from(new Set(policies.map((p) => p.category)))],
    [policies]
  );

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return policies.filter((p) => {
      const matchCat = categoryFilter === "All" || p.category === categoryFilter;
      const matchQ = [p.name, p.category, p.version, p.overview]
        .join(" ")
        .toLowerCase()
        .includes(q);
      return matchCat && matchQ;
    });
  }, [policies, search, categoryFilter]);

  const activePolicy =
    filtered.find((p) => p.id === selectedId) ?? filtered[0] ?? null;

  const handleCreateDemoPolicy = () => {
    if (!newName.trim()) {
      notify("Enter a policy name to create a local demo policy.", "warning");
      return;
    }
    const limitNum = Number(newLimit) || 25000;
    const record: PolicyRecord = {
      id: `pol-demo-${Date.now()}`,
      name: newName.trim(),
      category: newCategory,
      version: "v0.1 (Local Demo)",
      effectiveDate: new Date().toISOString().slice(0, 10),
      lastUpdated: "Just now",
      status: "Draft (Local)",
      overview: "Locally created demonstration policy. Server-side policy indexing is not connected yet.",
      rules: [
        {
          id: `rule-demo-${Date.now()}`,
          title: `${newCategory} Demo Limit`,
          condition: "Claim amount must be within the local demonstration threshold.",
          limitText: `₹${limitNum.toLocaleString("en-IN")} per claim`,
          limitAmount: limitNum,
          requiredEvidence: ["Itemized invoice or receipt"],
          exceptions: "Local demonstration rule only.",
        },
      ],
      versions: [
        {
          version: "v0.1",
          effectiveDate: new Date().toISOString().slice(0, 10),
          summary: "Created locally in Policy Library demo.",
          author: "Workspace Admin (Local)",
        },
      ],
    };
    addDemoPolicy(record);
    setSelectedId(record.id);
    setNewName("");
    setModalOpen(false);
    notify("Demo policy added locally.", "success");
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
            GOVERNANCE & RULES
          </div>
          <div className="rt-row" style={{ flexWrap: "wrap" }}>
            <h1 className="rt-page-title">Policy Library</h1>
            <Badge tone="demo">EXAMPLE POLICIES</Badge>
          </div>
          <p className="rt-page-desc">
            Organize the rules and supporting documents used to evaluate reimbursement claims.
          </p>
        </div>

        <Button variant="primary" onClick={() => setModalOpen(true)}>
          <Plus size={16} /> Add Demo Policy
        </Button>
      </section>

      <div className="rt-two-col">
        {/* Policy List */}
        <Card className="rt-stack-md">
          <div className="rt-row" style={{ flexWrap: "wrap" }}>
            <div style={{ flex: 1, minWidth: "180px" }}>
              <SearchInput
                value={search}
                onChange={setSearch}
                placeholder="Search policies..."
                ariaLabel="Search policies"
              />
            </div>
            <select
              className="rt-select"
              aria-label="Filter policies by category"
              value={categoryFilter}
              onChange={(e) => setCategoryFilter(e.target.value)}
              style={{ width: "200px", minHeight: "38px" }}
            >
              {categories.map((cat) => (
                <option key={cat} value={cat}>
                  {cat === "All" ? "All categories" : cat}
                </option>
              ))}
            </select>
          </div>

          {filtered.length === 0 ? (
            <EmptyState
              icon={FileCheck2}
              title="No matching policies"
              description="Try another search term or category filter."
              action={
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => {
                    setSearch("");
                    setCategoryFilter("All");
                  }}
                >
                  Clear filters
                </Button>
              }
            />
          ) : (
            <div className="rt-stack-xs">
              {filtered.map((policy) => {
                const isSelected = activePolicy?.id === policy.id;
                return (
                  <button
                    key={policy.id}
                    type="button"
                    className={`rt-card rt-card-interactive ${isSelected ? "rt-card-selected" : ""}`}
                    style={{
                      padding: "14px 16px",
                      textAlign: "left",
                      cursor: "pointer",
                      width: "100%",
                    }}
                    onClick={() => setSelectedId(policy.id)}
                  >
                    <div className="rt-row-between" style={{ gap: "10px" }}>
                      <strong style={{ fontSize: "var(--rt-text-base)", color: "var(--rt-text-primary)" }}>
                        {policy.name}
                      </strong>
                      <Badge tone={policy.status === "Illustrative" ? "demo" : "info"}>
                        {policy.status}
                      </Badge>
                    </div>
                    <div
                      style={{
                        marginTop: "6px",
                        fontSize: "var(--rt-text-meta)",
                        color: "var(--rt-text-muted)",
                      }}
                    >
                      {policy.category} · {policy.version} · Effective {policy.effectiveDate} ·{" "}
                      {policy.rules.length} rule{policy.rules.length === 1 ? "" : "s"}
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </Card>

        {/* Policy Detail */}
        {activePolicy && (
          <Card className="rt-stack-md">
            <div>
              <div className="rt-row-between" style={{ flexWrap: "wrap" }}>
                <span className="rt-kicker">{activePolicy.category}</span>
                <Badge tone="demo">Example Policy — Not Live Corporate Policy</Badge>
              </div>
              <h2 style={{ margin: "6px 0 6px", fontSize: "var(--rt-text-section)" }}>
                {activePolicy.name}
              </h2>
              <p style={{ margin: 0, fontSize: "var(--rt-text-sm)", color: "var(--rt-text-secondary)" }}>
                {activePolicy.overview}
              </p>
            </div>

            <div className="rt-stack-sm">
              <div className="rt-row">
                <ShieldCheck size={17} color="var(--rt-green-700)" />
                <strong style={{ fontSize: "var(--rt-text-card)" }}>
                  Structured Rules ({activePolicy.rules.length})
                </strong>
              </div>

              {activePolicy.rules.map((rule) => (
                <div
                  key={rule.id}
                  style={{
                    padding: "14px",
                    borderRadius: "var(--rt-radius-md)",
                    background: "var(--rt-bg-muted)",
                    border: "1px solid var(--rt-border-subtle)",
                  }}
                >
                  <div className="rt-row-between" style={{ marginBottom: "6px" }}>
                    <strong style={{ fontSize: "var(--rt-text-sm)" }}>{rule.title}</strong>
                    <Badge tone="neutral">{rule.limitText}</Badge>
                  </div>
                  <p style={{ margin: "0 0 8px", fontSize: "var(--rt-text-sm)", color: "var(--rt-text-secondary)" }}>
                    {rule.condition}
                  </p>
                  <div style={{ fontSize: "var(--rt-text-meta)", color: "var(--rt-text-muted)" }}>
                    <strong>Required evidence:</strong> {rule.requiredEvidence.join(", ")}
                  </div>
                  <div style={{ marginTop: "4px", fontSize: "var(--rt-text-meta)", color: "var(--rt-text-muted)" }}>
                    <strong>Exceptions:</strong> {rule.exceptions}
                  </div>
                </div>
              ))}
            </div>

            <div className="rt-stack-xs">
              <div className="rt-row">
                <History size={16} color="var(--rt-text-muted)" />
                <strong style={{ fontSize: "var(--rt-text-sm)" }}>Version History</strong>
              </div>
              {activePolicy.versions.map((ver) => (
                <div
                  key={ver.version}
                  style={{
                    fontSize: "var(--rt-text-meta)",
                    color: "var(--rt-text-secondary)",
                    padding: "8px 10px",
                    borderLeft: "2px solid var(--rt-border-strong)",
                  }}
                >
                  <strong>{ver.version}</strong> ({ver.effectiveDate}) — {ver.summary}
                </div>
              ))}
            </div>
          </Card>
        )}
      </div>

      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title="Add Demo Policy"
        subtitle="Creates a local demonstration policy record. Actual policy document upload is not connected yet."
      >
        <div className="rt-stack-md">
          <div className="rt-field">
            <label className="rt-label" htmlFor="pol-name">
              Policy name <span className="rt-required">*</span>
            </label>
            <input
              id="pol-name"
              className="rt-input"
              placeholder="e.g., Remote Equipment Stipend Policy"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
            />
          </div>

          <div className="rt-field">
            <label className="rt-label" htmlFor="pol-cat">
              Category
            </label>
            <select
              id="pol-cat"
              className="rt-select"
              value={newCategory}
              onChange={(e) => setNewCategory(e.target.value)}
            >
              <option value="Software & SaaS">Software & SaaS</option>
              <option value="Travel & Accommodation">Travel & Accommodation</option>
              <option value="Office Expenses">Office Expenses</option>
              <option value="Professional Services">Professional Services</option>
              <option value="Hardware Purchases">Hardware Purchases</option>
            </select>
          </div>

          <div className="rt-field">
            <label className="rt-label" htmlFor="pol-limit">
              Illustrative limit (INR)
            </label>
            <input
              id="pol-limit"
              type="number"
              className="rt-input"
              value={newLimit}
              onChange={(e) => setNewLimit(e.target.value)}
            />
          </div>

          <div className="rt-row-between">
            <Button variant="secondary" onClick={() => setModalOpen(false)}>
              Cancel
            </Button>
            <Button variant="primary" onClick={handleCreateDemoPolicy}>
              Create Local Demo Policy
            </Button>
          </div>
        </div>
      </Modal>
    </motion.div>
  );
}

export function PoliciesPage() {
  const { dataMode } = useAppContext();
  return dataMode === "api" ? <ApiPoliciesWorkspace /> : <DemoPoliciesPage />;
}

function ApiPoliciesWorkspace() {
  const { apiPolicies, apiLoading, apiError, refreshApiData } = useAppContext();
  const [search, setSearch] = useState("");
  const [selectedId, setSelectedId] = useState("");
  const [createOpen, setCreateOpen] = useState(false);
  const [versionOpen, setVersionOpen] = useState(false);
  const [policyName, setPolicyName] = useState("");
  const [policyCategory, setPolicyCategory] = useState("Travel & Accommodation");
  const [policySummary, setPolicySummary] = useState("");
  const [effectiveFrom, setEffectiveFrom] = useState(new Date().toISOString().slice(0, 10));
  const [versionSummary, setVersionSummary] = useState("");
  const [versionEffectiveFrom, setVersionEffectiveFrom] = useState(new Date().toISOString().slice(0, 10));
  const [editName, setEditName] = useState("");
  const [editCategory, setEditCategory] = useState("");
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const [astKind, setAstKind] = useState("category_restriction");
  const [astTitle, setAstTitle] = useState("");
  const [allowedCategories, setAllowedCategories] = useState("");
  const [astValidation, setAstValidation] = useState<Record<string, unknown> | null>(null);
  const [astLimit, setAstLimit] = useState("100.00");
  const [astCurrency, setAstCurrency] = useState("USD");
  const [astField, setAstField] = useState("claim.amount");
  const [astRoles, setAstRoles] = useState("");
  const [astRegions, setAstRegions] = useState("");
  const [astDocumentType, setAstDocumentType] = useState("receipt");
  const [astMinimumCount, setAstMinimumCount] = useState("1");
  const [astFrom, setAstFrom] = useState(new Date().toISOString().slice(0, 10));
  const [astThrough, setAstThrough] = useState("2099-12-31");

  const filtered = apiPolicies.filter((policy) =>
    `${policy.name} ${policy.category} ${policy.status}`.toLowerCase().includes(search.trim().toLowerCase())
  );
  const activePolicy =
    filtered.find((policy) => policy.id === selectedId) ?? filtered[0] ?? null;
  const currentVersion = activePolicy?.versions.find(
    (version) => version.id === activePolicy.current_version_id
  ) ?? null;

  const runAction = async (action: () => Promise<void>) => {
    setSaving(true);
    setActionError(null);
    try {
      await action();
    } catch (error) {
      setActionError(getErrorMessage(error));
    } finally {
      setSaving(false);
    }
  };

  const handleCreate = () => runAction(async () => {
    const policy = await createPolicy({
      name: policyName.trim(),
      category: policyCategory,
      summary: policySummary.trim(),
      effective_from: effectiveFrom,
      rules: [],
    });
    setSelectedId(policy.id);
    setEditName(policy.name);
    setEditCategory(policy.category);
    setPolicyName("");
    setPolicySummary("");
    setCreateOpen(false);
    await refreshApiData();
  });

  const handleSaveMetadata = () => {
    if (!activePolicy) return;
    void runAction(async () => {
      const updated = await updatePolicy(activePolicy.id, {
        name: editName.trim() || activePolicy.name,
        category: editCategory.trim() || activePolicy.category,
      });
      setSelectedId(updated.id);
      await refreshApiData();
    });
  };

  const handleLifecycle = (action: "submit_review" | "publish" | "archive") => {
    if (!activePolicy) return;
    void runAction(async () => {
      const version = activePolicy.versions.find((item) => item.id === activePolicy.current_version_id);
      if (!version) throw new Error("No current policy version is available.");
      await transitionPolicyLifecycle(activePolicy.id, version.id, {
        action,
        reason: action === "archive" ? "Administrative archival" : undefined,
      });
      await refreshApiData();
    });
  };

  const buildAstConfiguration = (): Record<string, unknown> => {
    const categories = allowedCategories.split(",").map((item) => item.trim()).filter(Boolean);
    let rule: Record<string, unknown>;
    if (astKind === "category_restriction") {
      rule = { kind: astKind, allowed_categories: categories };
    } else if (astKind === "transaction_cap") {
      rule = { kind: astKind, amount_field: astField, limit: astLimit, currency: astCurrency, operator: "less_than_or_equal" };
    } else if (astKind === "period_cap") {
      rule = { kind: astKind, period: "monthly", amount_field: astField, limit: astLimit, currency: astCurrency, employee_field: "employee.employee_id" };
    } else if (astKind === "currency_restriction") {
      rule = { kind: astKind, allowed: [astCurrency] };
    } else if (astKind === "role_scope") {
      rule = { kind: astKind, roles: astRoles.split(",").map((item) => item.trim()).filter(Boolean), as_of_field: "claim.expense_date" };
    } else if (astKind === "geographic_scope") {
      rule = { kind: astKind, regions: astRegions.split(",").map((item) => item.trim()).filter(Boolean), as_of_field: "claim.expense_date" };
    } else if (astKind === "required_evidence") {
      rule = { kind: astKind, document_type: astDocumentType, minimum_count: Number(astMinimumCount) || 1 };
    } else if (astKind === "effective_date_restriction") {
      rule = { kind: astKind, from: astFrom, through: astThrough };
    } else if (astKind === "approval_requirement") {
      rule = { kind: astKind, condition: { kind: "comparison", field: "claim.amount", operator: "greater_than", value: astLimit }, approval_field: "approval.record_status", required_status: "approved" };
    } else if (astKind === "exception") {
      rule = { kind: astKind, condition: { kind: "comparison", field: "claim.amount", operator: "greater_than", value: astLimit }, target_rule_ids: ["*"], effect: "exclude_rule" };
    } else {
      rule = { kind: "eligibility", condition: { kind: "existence", field: "claim.category", operator: "exists" } };
    }
    return { schema_version: "policy-rule-ast/1.0", rule, applicability: null };
  };

  const astReady = astKind === "category_restriction"
    ? Boolean(allowedCategories.trim())
    : astKind === "role_scope"
      ? Boolean(astRoles.trim())
      : astKind === "geographic_scope"
        ? Boolean(astRegions.trim())
        : true;

  const handleCreateVersion = () => {
    if (!activePolicy) return;
    void runAction(async () => {
      await createPolicyVersion(activePolicy.id, {
        summary: versionSummary.trim(),
        effective_from: versionEffectiveFrom,
        rules: [],
      });
      setVersionSummary("");
      setVersionOpen(false);
      await refreshApiData();
    });
  };

  const handleValidateAst = () => {
    if (!activePolicy || !currentVersion) return;
    void runAction(async () => {
      const configuration = buildAstConfiguration();
      const result = await validateCanonicalAst(activePolicy.id, currentVersion.id, configuration);
      setAstValidation(result);
    });
  };

  const handleCreateAstRule = () => {
    if (!activePolicy || !currentVersion) return;
    void runAction(async () => {
      const configuration = buildAstConfiguration();
      await createCanonicalAstRule(activePolicy.id, currentVersion.id, {
        rule_code: `AST-${Date.now().toString().slice(-6)}`,
        title: astTitle.trim() || "Structured policy rule",
        description: "Draft canonical AST rule",
        rule_configuration: configuration,
        priority: 100,
      });
      setAstValidation(null);
      await refreshApiData();
    });
  };

  return (
    <motion.div className="rt-stack-lg" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.2 }}>
      <section className="rt-page-header" style={{ marginBottom: 0 }}>
        <div>
          <div className="rt-eyebrow"><span className="rt-eyebrow-line" aria-hidden="true" />GOVERNANCE & RULES</div>
          <div className="rt-row" style={{ flexWrap: "wrap" }}>
            <h1 className="rt-page-title">Policy Library</h1>
            <Badge tone="info">LIVE POLICY RECORDS</Badge>
          </div>
          <p className="rt-page-desc">Workspace policies and immutable version history. Rules are stored, not executed.</p>
        </div>
        <Button variant="primary" onClick={() => setCreateOpen(true)}><Plus size={16} /> Add Policy</Button>
      </section>

      {apiError && <div role="alert" className="rt-card rt-row-between"><span>{apiError}</span><Button size="sm" variant="secondary" onClick={() => void refreshApiData()}>Retry</Button></div>}
      {actionError && <div role="alert" className="rt-card" style={{ color: "var(--rt-error-text)" }}>{actionError}</div>}
      {apiLoading && <div role="status" className="rt-page-desc">Loading policy records…</div>}

      <div className="rt-two-col">
        <Card className="rt-stack-md">
          <SearchInput value={search} onChange={setSearch} placeholder="Search policies…" ariaLabel="Search policies" />
          {filtered.length === 0 ? (
            <EmptyState icon={FileCheck2} title="No persisted policies" description={search ? "No policies match this search." : "Create a policy record to begin versioned policy management."} />
          ) : filtered.map((policy) => (
            <button
              key={policy.id}
              type="button"
              className={`rt-card rt-card-interactive ${activePolicy?.id === policy.id ? "rt-card-selected" : ""}`}
              style={{ width: "100%", textAlign: "left", cursor: "pointer" }}
              onClick={() => {
                setSelectedId(policy.id);
                setEditName(policy.name);
                setEditCategory(policy.category);
              }}
            >
              <div className="rt-row-between"><strong>{policy.name}</strong><Badge tone={policy.status === "published" ? "success" : policy.status === "archived" ? "neutral" : "info"}>{policy.status}</Badge></div>
              <div className="rt-page-desc" style={{ marginTop: "5px" }}>{policy.category} · {policy.versions.length} version{policy.versions.length === 1 ? "" : "s"}</div>
            </button>
          ))}
        </Card>

        {activePolicy && (
          <Card className="rt-stack-md">
            <div className="rt-row-between" style={{ flexWrap: "wrap" }}>
              <div><span className="rt-kicker">{activePolicy.category}</span><h2 style={{ margin: "6px 0" }}>{activePolicy.name}</h2></div>
              <div className="rt-row">
                {currentVersion?.status === "draft" && <Button size="sm" variant="secondary" disabled={saving} onClick={() => handleLifecycle("submit_review")}>Submit for review</Button>}
                {currentVersion?.status === "review" && <Button size="sm" variant="secondary" disabled={saving} onClick={() => handleLifecycle("publish")}>Publish</Button>}
                {activePolicy.status !== "archived" && <Button size="sm" variant="secondary" disabled={saving} onClick={() => handleLifecycle("archive")}>Archive</Button>}
                {activePolicy.status === "published" && <Button size="sm" variant="primary" onClick={() => setVersionOpen(true)}>New Version</Button>}
              </div>
            </div>

            {activePolicy.status === "draft" && (
              <div className="rt-form-grid">
                <div className="rt-field"><label className="rt-label" htmlFor="api-policy-name">Draft name</label><input id="api-policy-name" className="rt-input" value={editName || activePolicy.name} onChange={(event) => setEditName(event.target.value)} /></div>
                <div className="rt-field"><label className="rt-label" htmlFor="api-policy-category">Draft category</label><input id="api-policy-category" className="rt-input" value={editCategory || activePolicy.category} onChange={(event) => setEditCategory(event.target.value)} /></div>
                <div><Button size="sm" variant="secondary" disabled={saving} onClick={handleSaveMetadata}>Save draft metadata</Button></div>
              </div>
            )}

            <div className="rt-stack-sm">
              <div className="rt-row"><ShieldCheck size={17} color="var(--rt-green-700)" /><strong>Current version {currentVersion ? `v${currentVersion.version_number}` : "unavailable"}</strong></div>
              {currentVersion?.status === "draft" && (
                <div className="rt-card rt-stack-sm">
                  <strong>Structured canonical AST draft</strong>
                  <div className="rt-form-grid">
                    <div className="rt-field">
                      <label className="rt-label" htmlFor="ast-kind">Rule kind</label>
                      <select id="ast-kind" className="rt-select" value={astKind} onChange={(event) => setAstKind(event.target.value)}>
                        <option value="eligibility">Eligibility</option>
                        <option value="category_restriction">Category restriction</option>
                        <option value="transaction_cap">Transaction cap</option>
                        <option value="period_cap">Period cap</option>
                        <option value="currency_restriction">Currency restriction</option>
                        <option value="role_scope">Role scope</option>
                        <option value="geographic_scope">Geographic scope</option>
                        <option value="required_evidence">Required evidence</option>
                        <option value="exception">Exception</option>
                        <option value="approval_requirement">Approval requirement</option>
                        <option value="effective_date_restriction">Effective date restriction</option>
                      </select>
                    </div>
                    <div className="rt-field">
                      <label className="rt-label" htmlFor="ast-title">Rule title</label>
                      <input id="ast-title" className="rt-input" value={astTitle} onChange={(event) => setAstTitle(event.target.value)} />
                    </div>
                    {astKind === "category_restriction" && (
                      <div className="rt-field">
                        <label className="rt-label" htmlFor="allowed-categories">Allowed categories (comma separated)</label>
                        <input id="allowed-categories" className="rt-input" value={allowedCategories} onChange={(event) => setAllowedCategories(event.target.value)} />
                      </div>
                    )}
                    {["transaction_cap", "period_cap", "approval_requirement", "exception"].includes(astKind) && (
                      <>
                        <div className="rt-field"><label className="rt-label" htmlFor="ast-limit">Decimal limit</label><input id="ast-limit" className="rt-input" value={astLimit} onChange={(event) => setAstLimit(event.target.value)} /></div>
                        <div className="rt-field"><label className="rt-label" htmlFor="ast-currency">Currency</label><input id="ast-currency" className="rt-input" value={astCurrency} onChange={(event) => setAstCurrency(event.target.value.toUpperCase())} /></div>
                        {astKind !== "approval_requirement" && astKind !== "exception" && (
                          <div className="rt-field"><label className="rt-label" htmlFor="ast-field">Amount field</label><select id="ast-field" className="rt-select" value={astField} onChange={(event) => setAstField(event.target.value)}><option value="claim.amount">claim.amount</option><option value="receipt.total_amount">receipt.total_amount</option></select></div>
                        )}
                      </>
                    )}
                    {astKind === "currency_restriction" && (
                      <div className="rt-field"><label className="rt-label" htmlFor="ast-currency-only">Allowed currency</label><input id="ast-currency-only" className="rt-input" value={astCurrency} onChange={(event) => setAstCurrency(event.target.value.toUpperCase())} /></div>
                    )}
                    {astKind === "role_scope" && (
                      <div className="rt-field"><label className="rt-label" htmlFor="ast-roles">Allowed roles (comma separated)</label><input id="ast-roles" className="rt-input" value={astRoles} onChange={(event) => setAstRoles(event.target.value)} /></div>
                    )}
                    {astKind === "geographic_scope" && (
                      <div className="rt-field"><label className="rt-label" htmlFor="ast-regions">Allowed regions (comma separated)</label><input id="ast-regions" className="rt-input" value={astRegions} onChange={(event) => setAstRegions(event.target.value)} /></div>
                    )}
                    {astKind === "required_evidence" && (
                      <>
                        <div className="rt-field"><label className="rt-label" htmlFor="ast-document-type">Document type</label><select id="ast-document-type" className="rt-select" value={astDocumentType} onChange={(event) => setAstDocumentType(event.target.value)}><option value="receipt">Receipt</option><option value="invoice">Invoice</option></select></div>
                        <div className="rt-field"><label className="rt-label" htmlFor="ast-min-count">Minimum count</label><input id="ast-min-count" type="number" min="1" max="50" className="rt-input" value={astMinimumCount} onChange={(event) => setAstMinimumCount(event.target.value)} /></div>
                      </>
                    )}
                    {astKind === "effective_date_restriction" && (
                      <>
                        <div className="rt-field"><label className="rt-label" htmlFor="ast-from">From</label><input id="ast-from" type="date" className="rt-input" value={astFrom} onChange={(event) => setAstFrom(event.target.value)} /></div>
                        <div className="rt-field"><label className="rt-label" htmlFor="ast-through">Through</label><input id="ast-through" type="date" className="rt-input" value={astThrough} onChange={(event) => setAstThrough(event.target.value)} /></div>
                      </>
                    )}
                  </div>
                  <div className="rt-row">
                    <Button size="sm" variant="secondary" disabled={saving} onClick={handleValidateAst}>Validate AST</Button>
                    <Button size="sm" variant="primary" disabled={saving || !astReady} onClick={handleCreateAstRule}>Add structured rule</Button>
                  </div>
                  {astValidation && <pre className="rt-card" style={{ margin: 0, whiteSpace: "pre-wrap", fontSize: "12px" }}>{JSON.stringify(astValidation, null, 2)}</pre>}
                </div>
              )}
              {currentVersion?.rules.length ? currentVersion.rules.map((rule) => (
                <div key={rule.id} className="rt-card">
                  <div className="rt-row-between"><strong>{rule.title}</strong><Badge tone="neutral">{rule.rule_type}</Badge></div>
                  <p className="rt-page-desc">{rule.description}</p>
                  <div className="rt-page-desc">{JSON.stringify(rule.rule_configuration)}</div>
                </div>
              )) : <p className="rt-page-desc">This version has no structured rules.</p>}
            </div>

            <div className="rt-stack-xs">
              <div className="rt-row"><History size={16} color="var(--rt-text-muted)" /><strong>Version history</strong></div>
              {activePolicy.versions.map((version) => (
                <div key={version.id} className="rt-card rt-row-between">
                  <span><strong>v{version.version_number}</strong> · {version.effective_from} · {version.summary}</span>
                  <Badge tone={version.status === "published" ? "success" : "neutral"}>{version.status}</Badge>
                </div>
              ))}
            </div>
            <p className="rt-page-desc" style={{ margin: 0 }}>Policy rules are stored as validated data. They have not been applied to any case by a reasoning engine.</p>
          </Card>
        )}
      </div>

      <Modal open={createOpen} onClose={() => setCreateOpen(false)} title="Create policy" subtitle="Creates a persisted draft and its first version.">
        <div className="rt-stack-md">
          <div className="rt-field"><label className="rt-label" htmlFor="api-policy-create-name">Policy name</label><input id="api-policy-create-name" className="rt-input" value={policyName} onChange={(event) => setPolicyName(event.target.value)} /></div>
          <div className="rt-field"><label className="rt-label" htmlFor="api-policy-create-category">Category</label><input id="api-policy-create-category" className="rt-input" value={policyCategory} onChange={(event) => setPolicyCategory(event.target.value)} /></div>
          <div className="rt-field"><label className="rt-label" htmlFor="api-policy-create-summary">Version summary</label><textarea id="api-policy-create-summary" className="rt-textarea" value={policySummary} onChange={(event) => setPolicySummary(event.target.value)} /></div>
          <div className="rt-field"><label className="rt-label" htmlFor="api-policy-create-date">Effective from</label><input id="api-policy-create-date" type="date" className="rt-input" value={effectiveFrom} onChange={(event) => setEffectiveFrom(event.target.value)} /></div>
          <div className="rt-row-between"><Button variant="secondary" onClick={() => setCreateOpen(false)}>Cancel</Button><Button variant="primary" disabled={saving || !policyName.trim() || !policySummary.trim()} onClick={() => void handleCreate()}>Create draft</Button></div>
        </div>
      </Modal>

      <Modal open={versionOpen} onClose={() => setVersionOpen(false)} title="Create policy version" subtitle="Published versions remain unchanged.">
        <div className="rt-stack-md">
          <div className="rt-field"><label className="rt-label" htmlFor="api-policy-version-summary">Version summary</label><textarea id="api-policy-version-summary" className="rt-textarea" value={versionSummary} onChange={(event) => setVersionSummary(event.target.value)} /></div>
          <div className="rt-field"><label className="rt-label" htmlFor="api-policy-version-date">Effective from</label><input id="api-policy-version-date" type="date" className="rt-input" value={versionEffectiveFrom} onChange={(event) => setVersionEffectiveFrom(event.target.value)} /></div>
          <div className="rt-row-between"><Button variant="secondary" onClick={() => setVersionOpen(false)}>Cancel</Button><Button variant="primary" disabled={saving || !versionSummary.trim()} onClick={handleCreateVersion}>Create version</Button></div>
        </div>
      </Modal>
    </motion.div>
  );
}
