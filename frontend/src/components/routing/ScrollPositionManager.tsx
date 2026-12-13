import { useEffect, useLayoutEffect, useRef } from "react";
import { useLocation, useNavigationType } from "react-router-dom";

const storagePrefix = "edulens:scroll-position:";

function readStoredPosition(kind: "entry" | "route", key: string): number | undefined {
  try {
    const storedValue = window.sessionStorage.getItem(`${storagePrefix}${kind}:${key}`);
    if (storedValue === null) return undefined;
    const position = Number(storedValue);
    return Number.isFinite(position) ? position : undefined;
  } catch {
    return undefined;
  }
}

function storePosition(kind: "entry" | "route", key: string, position: number) {
  try {
    window.sessionStorage.setItem(`${storagePrefix}${kind}:${key}`, String(position));
  } catch {
    // In-memory positions remain available when session storage is disabled.
  }
}

export function ScrollPositionManager() {
  const location = useLocation();
  const navigationType = useNavigationType();
  const positionsByEntry = useRef(new Map<string, number>());
  const positionsByRoute = useRef(new Map<string, number>());
  const previousRoute = useRef<string | null>(null);
  const restoringEntry = useRef<string | null>(null);
  const routeKey = `${location.pathname}${location.search}`;
  const activeEntry = useRef(location.key);
  const activeRoute = useRef(routeKey);
  activeEntry.current = location.key;
  activeRoute.current = routeKey;

  useEffect(() => {
    const previousMode = window.history.scrollRestoration;
    window.history.scrollRestoration = "manual";

    const restoreCachedPage = (event: PageTransitionEvent) => {
      if (!event.persisted) return;
      const position = positionsByEntry.current.get(activeEntry.current)
        ?? readStoredPosition("entry", activeEntry.current)
        ?? positionsByRoute.current.get(activeRoute.current)
        ?? readStoredPosition("route", activeRoute.current);
      if (position === undefined) return;

      const documentElement = document.documentElement;
      const previousInlineBehavior = documentElement.style.scrollBehavior;
      documentElement.style.scrollBehavior = "auto";
      window.requestAnimationFrame(() => {
        window.scrollTo({ top: position, left: 0, behavior: "auto" });
        window.requestAnimationFrame(() => {
          documentElement.style.scrollBehavior = previousInlineBehavior;
        });
      });
    };

    window.addEventListener("pageshow", restoreCachedPage);
    return () => {
      window.removeEventListener("pageshow", restoreCachedPage);
      window.history.scrollRestoration = previousMode;
    };
  }, []);

  useLayoutEffect(() => {
    const rememberPosition = () => {
      if (restoringEntry.current === location.key) return;
      positionsByEntry.current.set(location.key, window.scrollY);
      positionsByRoute.current.set(routeKey, window.scrollY);
      storePosition("entry", location.key, window.scrollY);
      storePosition("route", routeKey, window.scrollY);
    };

    window.addEventListener("scroll", rememberPosition, { passive: true });
    window.addEventListener("pagehide", rememberPosition);
    return () => {
      rememberPosition();
      window.removeEventListener("scroll", rememberPosition);
      window.removeEventListener("pagehide", rememberPosition);
    };
  }, [location.key, routeKey]);

  useLayoutEffect(() => {
    const routeBeforeNavigation = previousRoute.current;
    previousRoute.current = routeKey;
    const isCourseDetails = /^\/courses\/[^/]+$/.test(location.pathname);
    const returnedToCourseByLink = isCourseDetails && routeBeforeNavigation !== null && routeBeforeNavigation !== "/courses";
    const targetPosition = positionsByEntry.current.get(location.key)
      ?? readStoredPosition("entry", location.key)
      ?? (returnedToCourseByLink
        ? positionsByRoute.current.get(routeKey) ?? readStoredPosition("route", routeKey)
        : undefined);
    const documentElement = document.documentElement;
    const previousInlineBehavior = documentElement.style.scrollBehavior;

    const scrollInstantly = (top: number) => {
      documentElement.style.scrollBehavior = "auto";
      window.scrollTo({ top, left: 0, behavior: "auto" });
    };

    if (navigationType !== "POP" && !returnedToCourseByLink) {
      scrollInstantly(0);
      documentElement.style.scrollBehavior = previousInlineBehavior;
      return;
    }

    if (targetPosition === undefined) {
      scrollInstantly(0);
      documentElement.style.scrollBehavior = previousInlineBehavior;
      return;
    }

    let cancelled = false;
    let frameId = 0;
    let timeoutId = 0;
    restoringEntry.current = location.key;

    const restorePosition = () => {
      if (cancelled) return;
      scrollInstantly(targetPosition);
    };

    const finishRestoring = () => {
      if (cancelled) return;
      cancelled = true;
      window.cancelAnimationFrame(frameId);
      window.clearTimeout(timeoutId);
      resizeObserver.disconnect();
      if (restoringEntry.current === location.key) restoringEntry.current = null;
      documentElement.style.scrollBehavior = previousInlineBehavior;
      interruptionEvents.forEach((eventName) => window.removeEventListener(eventName, finishRestoring));
      window.removeEventListener("wheel", finishOnVerticalWheel);
    };

    const finishOnVerticalWheel = (event: WheelEvent) => {
      if (Math.abs(event.deltaY) > Math.abs(event.deltaX)) finishRestoring();
    };

    const resizeObserver = new ResizeObserver(() => {
      window.cancelAnimationFrame(frameId);
      frameId = window.requestAnimationFrame(restorePosition);
    });
    const interruptionEvents: Array<keyof WindowEventMap> = ["pointerdown", "keydown"];

    scrollInstantly(targetPosition);
    resizeObserver.observe(documentElement);
    interruptionEvents.forEach((eventName) => window.addEventListener(eventName, finishRestoring, { passive: true }));
    window.addEventListener("wheel", finishOnVerticalWheel, { passive: true });
    timeoutId = window.setTimeout(finishRestoring, 5000);

    return finishRestoring;
  }, [location.key, location.pathname, navigationType, routeKey]);

  return null;
}
