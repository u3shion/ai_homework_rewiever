import type { SVGProps } from "react";

export type IconName =
  | "home"
  | "courses"
  | "students"
  | "calendar"
  | "assignment"
  | "progress"
  | "board"
  | "search"
  | "bell"
  | "menu"
  | "close"
  | "logout"
  | "clock"
  | "chevron"
  | "check"
  | "alert"
  | "microphone"
  | "camera"
  | "phone"
  | "plus"
  | "edit"
  | "undo"
  | "redo"
  | "archive"
  | "trash"
  | "save"
  | "download"
  | "fullscreen"
  | "fullscreenExit"
  | "subjectMath"
  | "subjectBiology"
  | "subjectLanguage"
  | "subjectLiterature"
  | "subjectPhysics"
  | "subjectChemistry"
  | "subjectHistory"
  | "subjectGeography"
  | "subjectInformatics";

const paths: Record<IconName, React.ReactNode> = {
  home: <><path d="m3 11 9-8 9 8" /><path d="M5 10v10h14V10" /><path d="M9 20v-6h6v6" /></>,
  courses: <><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5z" /><path d="M4 5.5v15" /></>,
  students: <><circle cx="9" cy="8" r="3" /><circle cx="17" cy="9" r="2.5" /><path d="M3 20c0-4 2.5-6 6-6s6 2 6 6" /><path d="M15 15c3.5 0 6 1.5 6 5" /></>,
  calendar: <><rect x="3" y="5" width="18" height="16" rx="2" /><path d="M8 3v4M16 3v4M3 10h18" /></>,
  assignment: <><rect x="5" y="3" width="14" height="18" rx="2" /><path d="M9 3.5h6M9 9h6M9 13h6M9 17h4" /></>,
  progress: <><path d="M4 19V9M10 19V5M16 19v-7M22 19H2" /></>,
  board: <><rect x="3" y="4" width="18" height="14" rx="2" /><path d="m8 21 4-3 4 3M8 9h8M8 13h5" /></>,
  search: <><circle cx="11" cy="11" r="7" /><path d="m20 20-4-4" /></>,
  bell: <><path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9" /><path d="M10 21h4" /></>,
  menu: <path d="M4 7h16M4 12h16M4 17h16" />,
  close: <path d="m6 6 12 12M18 6 6 18" />,
  logout: <><path d="M10 4H5v16h5M14 8l4 4-4 4M8 12h10" /></>,
  clock: <><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></>,
  chevron: <path d="m9 6 6 6-6 6" />,
  check: <path d="m5 12 4 4L19 6" />,
  alert: <><path d="M12 3 2.5 20h19z" /><path d="M12 9v4M12 17h.01" /></>,
  microphone: <><rect x="9" y="3" width="6" height="12" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3M9 21h6" /></>,
  camera: <><path d="M15 10l5-3v10l-5-3z" /><rect x="3" y="6" width="12" height="12" rx="2" /></>,
  phone: <path d="M4 13c4-3 12-3 16 0l-2 4-4-2v-3h-4v3l-4 2z" />,
  plus: <path d="M12 5v14M5 12h14" />,
  edit: <><path d="M4 20h4l11-11-4-4L4 16z" /><path d="m13.5 6.5 4 4" /></>,
  undo: <><path d="M4 8V3m0 5h5" /><path d="M5.5 6.5A8 8 0 1 1 4 14" /></>,
  redo: <><path d="M20 8V3m0 5h-5" /><path d="M18.5 6.5A8 8 0 1 0 20 14" /></>,
  archive: <><path d="M3 5h18v4H3z" /><path d="M5 9v11h14V9M9 13h6" /></>,
  trash: <><path d="M4 7h16M9 7V4h6v3M7 7l1 13h8l1-13M10 11v5M14 11v5" /></>,
  save: <><path d="M5 3h12l2 2v16H5z" /><path d="M8 3v6h8V3M8 21v-7h8v7" /></>,
  download: <><path d="M12 3v12" /><path d="m7 10 5 5 5-5" /><path d="M5 20h14" /></>,
  fullscreen: <><path d="M8 3H3v5M16 3h5v5M21 16v5h-5M8 21H3v-5" /></>,
  fullscreenExit: <><path d="m9 6-6 6 6 6" /><path d="M3 12h18" /></>,
  subjectMath: <><rect x="3" y="3" width="18" height="18" rx="4" /><path d="M7 8h4M9 6v4M14.5 7.5h3M7 15h4M14.5 13.5l3 3M17.5 13.5l-3 3" /></>,
  subjectBiology: <><path d="M19 4C11 4 5 8 5 15c0 3 2 5 5 5 7 0 10-8 9-16Z" /><path d="M5 20c2-5 5-8 10-11" /><path d="M10 15c1 0 3 1 4 2M11 12c0-1 0-2-1-3" /></>,
  subjectLanguage: <><path d="m4 19 6-14 6 14M6 15h8" /><path d="M16 7h5M18.5 7v12M16 19h5" /></>,
  subjectLiterature: <><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H12v17H6.5A2.5 2.5 0 0 0 4 22Z" /><path d="M20 5.5A2.5 2.5 0 0 0 17.5 3H12v17h5.5A2.5 2.5 0 0 1 20 22Z" /></>,
  subjectPhysics: <><circle cx="12" cy="12" r="1.7" /><ellipse cx="12" cy="12" rx="9" ry="3.5" /><ellipse cx="12" cy="12" rx="9" ry="3.5" transform="rotate(60 12 12)" /><ellipse cx="12" cy="12" rx="9" ry="3.5" transform="rotate(120 12 12)" /></>,
  subjectChemistry: <><path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3" /><path d="M7.5 16h9M9 13h6" /></>,
  subjectHistory: <><path d="M3 8h18L12 3 3 8ZM5 20h14M4 17h16M6 8v9M10 8v9M14 8v9M18 8v9" /></>,
  subjectGeography: <><circle cx="12" cy="12" r="9" /><path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18" /></>,
  subjectInformatics: <><rect x="3" y="4" width="18" height="16" rx="3" /><path d="m9 9-3 3 3 3M15 9l3 3-3 3M13 8l-2 8" /></>,
};

interface IconProps extends SVGProps<SVGSVGElement> {
  name: IconName;
  size?: number;
}

export function Icon({ name, size = 20, ...props }: IconProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      {...props}
    >
      {paths[name]}
    </svg>
  );
}
