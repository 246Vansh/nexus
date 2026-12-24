import type { H3Event } from "h3";

/** Forwards a request unchanged to the API, so the browser only ever sees one origin. */
export function forwardToApi(event: H3Event) {
  const { apiOrigin } = useRuntimeConfig(event);
  return proxyRequest(event, `${apiOrigin}${event.path}`);
}
