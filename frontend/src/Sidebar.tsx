export const Sidebar = ({ onSelect }: { onSelect: (page: string) => void }) => {
  const items = [
    { id: "dashboard", label: "Dashboard" },
    { id: "projects", label: "Projects" },
    { id: "findings", label: "Findings" },
    { id: "jobs", label: "Jobs" },
    { id: "reports", label: "Reports" },
    { id: "settings", label: "Settings" },
  ];
  return (
    <nav className="nav">
      {items.map(item => (
        <a key={item.id} href="#" onClick={e => { e.preventDefault(); onSelect(item.id); }}>
          {item.label}
        </a>
      ))}
    </nav>
  );
};
