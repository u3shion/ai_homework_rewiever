import { useRef } from "react";

export type BoardElementKind = "text" | "sticky";

export interface BoardElement {
  id: string;
  type: BoardElementKind;
  x: number;
  y: number;
  width: number;
  height: number;
  text: string;
  color: string;
  fontSize: number;
}

interface DragState {
  id: string;
  pointerId: number;
  clientX: number;
  clientY: number;
  originX: number;
  originY: number;
}

export function BoardCanvas({
  elements,
  selectedId,
  onSelect,
  onElementsChange,
  readOnly = false,
}: {
  elements: BoardElement[];
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  onElementsChange: (elements: BoardElement[]) => void;
  readOnly?: boolean;
}) {
  const drag = useRef<DragState | null>(null);

  const handlePointerMove = (event: React.PointerEvent<HTMLDivElement>) => {
    const active = drag.current;
    if (readOnly || !active || active.pointerId !== event.pointerId) return;
    onElementsChange(elements.map((element) => element.id === active.id ? {
      ...element,
      x: Math.max(0, active.originX + event.clientX - active.clientX),
      y: Math.max(0, active.originY + event.clientY - active.clientY),
    } : element));
  };

  return (
    <div
      className="board-canvas"
      onPointerMove={handlePointerMove}
      onPointerUp={() => { drag.current = null; }}
      onPointerCancel={() => { drag.current = null; }}
      onPointerDown={(event) => { if (event.target === event.currentTarget) onSelect(null); }}
    >
      {elements.map((element) => (
        <button
          className={`board-element board-element--${element.type} ${selectedId === element.id ? "is-selected" : ""}`}
          key={element.id}
          style={{
            left: element.x,
            top: element.y,
            width: element.width,
            minHeight: element.height,
            backgroundColor: element.type === "sticky" ? element.color : "transparent",
            color: element.type === "text" ? element.color : undefined,
            fontSize: element.fontSize,
          }}
          onPointerDown={(event) => {
            event.stopPropagation();
            onSelect(element.id);
            if (readOnly) return;
            event.currentTarget.setPointerCapture(event.pointerId);
            drag.current = {
              id: element.id,
              pointerId: event.pointerId,
              clientX: event.clientX,
              clientY: event.clientY,
              originX: element.x,
              originY: element.y,
            };
          }}
          type="button"
        >
          {element.text || "Введите текст"}
        </button>
      ))}
      {!elements.length ? <div className="board-canvas__empty"><span>+</span><strong>Доска пока пустая</strong><p>Добавьте заметку или текст с панели инструментов.</p></div> : null}
    </div>
  );
}
