import "./ui.css";

export interface TabOption<T extends string> {
  id: T;
  label: string;
  count?: number;
}

interface TabsProps<T extends string> {
  items: TabOption<T>[];
  value: T;
  onChange: (next: T) => void;
  ariaLabel: string;
}

export function Tabs<T extends string>({
  items,
  value,
  onChange,
  ariaLabel,
}: TabsProps<T>) {
  return (
    <div className="rt-tabs" role="tablist" aria-label={ariaLabel}>
      {items.map((item) => {
        const active = item.id === value;
        return (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={active}
            className={`rt-tab ${active ? "active" : ""}`}
            onClick={() => onChange(item.id)}
          >
            <span>{item.label}</span>
            {typeof item.count === "number" && (
              <span
                style={{
                  fontSize: "var(--rt-text-meta)",
                  color: active ? "var(--rt-green-700)" : "var(--rt-text-muted)",
                }}
              >
                {item.count}
              </span>
            )}
          </button>
        );
      })}
    </div>
  );
}
