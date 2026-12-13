import type { MasteryTopic } from "../../api/types";

const SIZE = 560;
const CENTER = SIZE / 2;
const RADIUS = 170;
const LABEL_RADIUS = 224;
const LABEL_LINE_LENGTH = 18;
const LABEL_LINE_HEIGHT = 18;

function point(index: number, count: number, radius: number): [number, number] {
  const angle = -Math.PI / 2 + (index * Math.PI * 2) / count;
  return [CENTER + Math.cos(angle) * radius, CENTER + Math.sin(angle) * radius];
}

function polygonPoints(count: number, radius: number): string {
  return Array.from({ length: count }, (_, index) => point(index, count, radius).join(",")).join(" ");
}

function wrapLabel(label: string): string[] {
  const words = label.trim().split(/\s+/).flatMap((word) => {
    if (word.length <= LABEL_LINE_LENGTH) return [word];
    return word.match(new RegExp(`.{1,${LABEL_LINE_LENGTH}}`, "g")) ?? [word];
  });
  return words.reduce<string[]>((lines, word) => {
    const lastLine = lines.at(-1);
    if (!lastLine || `${lastLine} ${word}`.length > LABEL_LINE_LENGTH) lines.push(word);
    else lines[lines.length - 1] = `${lastLine} ${word}`;
    return lines;
  }, []);
}

export function MasteryRadar({ topics }: { topics: MasteryTopic[] }) {
  const axisCount = Math.max(8, topics.length);
  const slots = Array.from({ length: axisCount }, (_, index) => topics[index] ?? null);
  const result = slots
    .map((topic, index) => point(index, axisCount, RADIUS * ((topic?.mastery_score ?? 0) / 100)).join(","))
    .join(" ");

  return (
    <svg className="mastery-radar" viewBox={`0 0 ${SIZE} ${SIZE}`} role="img" aria-label="Карта усвоения тем">
      {[0.2, 0.4, 0.6, 0.8, 1].map((level) => (
        <polygon key={level} points={polygonPoints(axisCount, RADIUS * level)} className="mastery-radar__grid" />
      ))}
      {slots.map((topic, index) => {
        const [x, y] = point(index, axisCount, RADIUS);
        const [labelX, labelY] = point(index, axisCount, LABEL_RADIUS);
        const labelLines = topic ? wrapLabel(topic.title) : [];
        const labelStartY = labelY - ((labelLines.length - 1) * LABEL_LINE_HEIGHT) / 2;
        return (
          <g key={topic?.topic_id ?? `empty-${index}`}>
            <line x1={CENTER} y1={CENTER} x2={x} y2={y} className="mastery-radar__axis" />
            {topic ? <text x={labelX} y={labelStartY} textAnchor="middle" dominantBaseline="middle"><title>{topic.title}</title>{labelLines.map((line, lineIndex) => <tspan x={labelX} dy={lineIndex === 0 ? 0 : LABEL_LINE_HEIGHT} key={`${line}-${lineIndex}`}>{line}</tspan>)}</text> : null}
          </g>
        );
      })}
      <polygon points={result} className="mastery-radar__result" />
      {topics.map((topic, index) => {
        const [x, y] = point(index, axisCount, RADIUS * ((topic.mastery_score ?? 0) / 100));
        return <circle key={topic.topic_id} cx={x} cy={y} r="5" className="mastery-radar__point"><title>{topic.title}: {topic.mastery_score ?? "нет данных"}{topic.mastery_score === null ? "" : "%"}</title></circle>;
      })}
    </svg>
  );
}
