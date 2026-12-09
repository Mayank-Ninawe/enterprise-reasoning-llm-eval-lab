import type { PolicyRecord } from "../types";

export const DEMO_POLICIES: PolicyRecord[] = [
  {
    id: "pol-saas",
    name: "Software & SaaS Reimbursement Policy",
    category: "Software & SaaS",
    version: "v2.4 (Example)",
    effectiveDate: "2026-01-15",
    lastUpdated: "2026-11-02",
    status: "Illustrative",
    overview:
      "Illustrative policy governing team software subscriptions, developer tools, and cloud productivity licenses. Provided as sample data for RuleTrace reasoning demonstrations.",
    rules: [
      {
        id: "rule-saas-01",
        title: "SaaS Purchase Limit",
        condition: "Claim amount must be within the illustrative configured limit for team software.",
        limitText: "₹30,000 per claim",
        limitAmount: 30000,
        requiredEvidence: ["Itemized vendor invoice or tax receipt", "Cost center / team identifier"],
        exceptions: "Annual enterprise renewals above ₹30,000 require procurement pre-approval.",
      },
      {
        id: "rule-saas-02",
        title: "Active Billing Period Verification",
        condition: "Invoice must specify service start and end dates within the current fiscal year.",
        limitText: "12-month max term",
        requiredEvidence: ["Invoice line item showing billing dates"],
        exceptions: "Multi-year contracts must be routed through Finance.",
      },
    ],
    versions: [
      {
        version: "v2.4",
        effectiveDate: "2026-01-15",
        summary: "Updated illustrative team SaaS threshold to ₹30,000.",
        author: "Workspace Policy Demo",
      },
      {
        version: "v2.0",
        effectiveDate: "2025-04-01",
        summary: "Initial sample policy structure for Software & SaaS.",
        author: "Workspace Policy Demo",
      },
    ],
  },
  {
    id: "pol-travel",
    name: "Travel & Accommodation Policy",
    category: "Travel & Accommodation",
    version: "v3.1 (Example)",
    effectiveDate: "2026-02-01",
    lastUpdated: "2026-10-18",
    status: "Illustrative",
    overview:
      "Example guidelines for domestic business travel, hotel lodging, and local ground transit.",
    rules: [
      {
        id: "rule-travel-01",
        title: "Ground Transit Documentation",
        condition: "Total local transit claims above ₹2,000 require itemized trip receipts.",
        limitText: "₹15,000 per trip",
        limitAmount: 15000,
        requiredEvidence: ["Itemized cab/transit receipts", "Trip itinerary or calendar reference"],
        exceptions: "Summary spreadsheets alone are insufficient without individual receipts.",
      },
      {
        id: "rule-travel-02",
        title: "Nightly Lodging Cap",
        condition: "Standard hotel room rate must remain within illustrative metro tier limits.",
        limitText: "₹12,000 / night",
        limitAmount: 12000,
        requiredEvidence: ["Hotel folio with itemized room & tax charges"],
        exceptions: "Conference host hotel rates may be approved with event proof.",
      },
    ],
    versions: [
      {
        version: "v3.1",
        effectiveDate: "2026-02-01",
        summary: "Added itemized receipt requirement for ground transit over ₹2,000.",
        author: "Workspace Policy Demo",
      },
    ],
  },
  {
    id: "pol-prof",
    name: "Professional Services Policy",
    category: "Professional Services",
    version: "v1.8 (Example)",
    effectiveDate: "2026-03-01",
    lastUpdated: "2026-09-22",
    status: "Illustrative",
    overview:
      "Illustrative controls for external consulting, legal advisory, and security audit engagements.",
    rules: [
      {
        id: "rule-prof-01",
        title: "Consulting Pre-Approval Threshold",
        condition: "External advisory invoices exceeding ₹50,000 require signed VP pre-approval.",
        limitText: "₹50,000 without VP sign-off",
        limitAmount: 50000,
        requiredEvidence: ["Vendor invoice", "Signed VP pre-approval memo for claims > ₹50,000"],
        exceptions: "Urgent incident response retainers may be reviewed post-hoc by Finance.",
      },
    ],
    versions: [
      {
        version: "v1.8",
        effectiveDate: "2026-03-01",
        summary: "Defined ₹50,000 illustrative escalation threshold.",
        author: "Workspace Policy Demo",
      },
    ],
  },
  {
    id: "pol-hw",
    name: "Hardware Purchases Policy",
    category: "Hardware Purchases",
    version: "v2.1 (Example)",
    effectiveDate: "2026-01-01",
    lastUpdated: "2026-08-14",
    status: "Illustrative",
    overview:
      "Sample policy covering monitors, keyboards, docking stations, and ergonomic workstation equipment.",
    rules: [
      {
        id: "rule-hw-01",
        title: "Workstation Hardware Allowance",
        condition: "Employee-purchased monitors and peripherals must include a valid GST tax invoice.",
        limitText: "₹50,000 per cycle",
        limitAmount: 50000,
        requiredEvidence: ["GST tax invoice", "Serial number or asset tag confirmation"],
        exceptions: "Laptops and servers must be procured directly through IT.",
      },
    ],
    versions: [
      {
        version: "v2.1",
        effectiveDate: "2026-01-01",
        summary: "Consolidated peripheral and monitor allowance into single illustrative cap.",
        author: "Workspace Policy Demo",
      },
    ],
  },
  {
    id: "pol-office",
    name: "Office Expenses Policy",
    category: "Office Expenses",
    version: "v2.3 (Example)",
    effectiveDate: "2026-04-10",
    lastUpdated: "2026-11-12",
    status: "Illustrative",
    overview:
      "Example rules for coworking spaces, offsite meeting rooms, and team supplies.",
    rules: [
      {
        id: "rule-office-01",
        title: "Offsite Space & Catering Limit",
        condition: "Combined meeting room and catering expenses require manager review above ₹15,000.",
        limitText: "₹15,000 per offsite",
        limitAmount: 15000,
        requiredEvidence: ["Venue booking receipt", "Attendee count or team roster"],
        exceptions: "Split-category invoices with catering must be itemized.",
      },
    ],
    versions: [
      {
        version: "v2.3",
        effectiveDate: "2026-04-10",
        summary: "Clarified split-category review for coworking + catering receipts.",
        author: "Workspace Policy Demo",
      },
    ],
  },
];
