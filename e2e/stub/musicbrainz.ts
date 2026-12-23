// A MusicBrainz server for end-to-end runs that fails every lookup at once.
//
// The e2e apps have no outside network (compose.yaml) and are pointed here
// with BEETS_UI_MUSICBRAINZ_URL. Every request gets 400, a status Beets
// neither retries (as it does 429 and 5xx, for about 30 s) nor reads as "not
// found" (as it does 404), so each album waits at once with no candidates and
// a lookup_error. Each request's method and path is logged, so a failing run
// shows what Beets asked for. Run by the e2e image: `node stub/musicbrainz.ts`.
import { createServer } from "node:http";

const PORT = 8080;
const BODY = "beets-ui end-to-end stub: MusicBrainz lookups always fail here.\n";

const server = createServer((request, response) => {
  process.stdout.write(`${request.method ?? "?"} ${request.url ?? "?"}\n`);
  response.writeHead(400, { "Content-Type": "text/plain; charset=utf-8" });
  response.end(BODY);
});

server.listen(PORT, () => {
  process.stdout.write(`MusicBrainz stub listening on port ${PORT.toString()}\n`);
});

// Compose stops the service with SIGTERM. Nothing is kept, so exit at once.
process.on("SIGTERM", () => {
  process.exit(0);
});
