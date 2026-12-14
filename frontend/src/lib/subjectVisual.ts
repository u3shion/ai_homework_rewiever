import type { IconName } from "../components/ui/Icon";

export type SubjectVisual = {
  icon: IconName;
  tone: string;
  label: string;
};

export function getSubjectVisual(subjectTitle?: string): SubjectVisual {
  const title = subjectTitle?.toLocaleLowerCase("ru-RU") ?? "";
  if (/алгебр|геометр|математ/.test(title)) return { icon: "subjectMath", tone: "math", label: "Математика" };
  if (/биолог|окружающ|естествознан/.test(title)) return { icon: "subjectBiology", tone: "biology", label: "Биология" };
  if (/русск|англий|немец|француз|испан|язык/.test(title)) return { icon: "subjectLanguage", tone: "language", label: "Языки" };
  if (/литератур|чтени/.test(title)) return { icon: "subjectLiterature", tone: "literature", label: "Литература" };
  if (/физик/.test(title)) return { icon: "subjectPhysics", tone: "physics", label: "Физика" };
  if (/хими/.test(title)) return { icon: "subjectChemistry", tone: "chemistry", label: "Химия" };
  if (/истори|обществознан|право/.test(title)) return { icon: "subjectHistory", tone: "history", label: "История" };
  if (/географ/.test(title)) return { icon: "subjectGeography", tone: "geography", label: "География" };
  if (/информат|программ|робототех/.test(title)) return { icon: "subjectInformatics", tone: "informatics", label: "Информатика" };
  return { icon: "courses", tone: "default", label: "Учебный курс" };
}
