import { useNavigate } from "react-router-dom";
import { FileQuestion, LayoutDashboard } from "lucide-react";
import { Button } from "../components/ui/Button";
import { Card } from "../components/ui/Card";
import { EmptyState } from "../components/ui/EmptyState";

export function NotFoundPage() {
  const navigate = useNavigate();

  return (
    <Card>
      <EmptyState
        icon={FileQuestion}
        title="Page not found"
        description="The requested RuleTrace route does not exist."
        action={
          <Button variant="primary" onClick={() => navigate("/")}>
            <LayoutDashboard size={16} /> Back to Overview
          </Button>
        }
      />
    </Card>
  );
}
