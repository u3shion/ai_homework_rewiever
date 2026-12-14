interface AvatarProps {
  name: string;
  src?: string | null;
  size?: "small" | "medium" | "large";
  tone?: "blue" | "violet" | "green" | "orange";
}

export function Avatar({ name, src, size = "medium", tone = "blue" }: AvatarProps) {
  const initials = name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase();
  return (
    <span className={`avatar avatar--${size} avatar--${tone}`}>
      {src ? <img src={src} alt="" /> : initials}
    </span>
  );
}
