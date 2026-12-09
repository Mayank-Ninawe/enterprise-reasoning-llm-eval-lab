import type { NotificationRecord } from "../types";

export const DEMO_NOTIFICATIONS: NotificationRecord[] = [
  {
    id: "notif-1",
    title: "Case RT-2026-0147 flagged for human review",
    description: "Vertex Consulting (₹86,200) exceeds the ₹50,000 illustrative standard threshold.",
    timestampLabel: "Demo",
    read: false,
    targetRoute: "/cases/RT-2026-0147",
  },
  {
    id: "notif-2",
    title: "Missing itemized receipts on RT-2026-0145",
    description: "Urban Mobility Co. spreadsheet requires individual transit receipts.",
    timestampLabel: "Demo",
    read: false,
    targetRoute: "/cases/RT-2026-0145",
  },
  {
    id: "notif-3",
    title: "Backend reasoning engine not connected",
    description: "Workspace is running in local demonstration mode with sample data.",
    timestampLabel: "Demo",
    read: true,
    targetRoute: "/settings",
  },
];
