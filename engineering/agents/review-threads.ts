// Lists a PR's review threads, and replies to and resolves one, so the
// reviewer does not have to look up GraphQL thread IDs by hand.
// Procedure: engineering/agents/reviewer.md.
//
//   node engineering/agents/review-threads.ts list <pr>
//   node engineering/agents/review-threads.ts resolve <thread-id> "<what you checked>"
import { execFileSync } from "node:child_process";

const [command, target, body] = process.argv.slice(2);

if (command === "list" && target !== undefined && /^\d+$/.test(target)) {
  list(Number(target));
} else if (command === "resolve" && target !== undefined && body !== undefined && body !== "") {
  resolveThread(target, body);
} else {
  console.error("Usage:");
  console.error("  node engineering/agents/review-threads.ts list <pr>");
  console.error('  node engineering/agents/review-threads.ts resolve <thread-id> "<reply>"');
  process.exit(2);
}

function list(pr: number): void {
  const repo = graphql(
    `
      query ($owner: String!, $name: String!, $pr: Int!) {
        repository(owner: $owner, name: $name) {
          pullRequest(number: $pr) {
            reviewThreads(first: 100) {
              nodes {
                id
                isResolved
                isOutdated
                path
                line
                originalLine
                comments(first: 100) {
                  nodes {
                    author {
                      login
                    }
                    body
                  }
                }
              }
            }
          }
        }
      }
    `,
    { ...ownerAndName(), pr },
  );
  const threads = property(
    property(property(property(repo, "repository"), "pullRequest"), "reviewThreads"),
    "nodes",
  );
  if (!Array.isArray(threads) || threads.length === 0) {
    console.log(`PR #${String(pr)} has no review threads.`);
    return;
  }
  const nodes: unknown[] = threads;
  for (const thread of nodes) {
    const comments = property(property(thread, "comments"), "nodes");
    const all: unknown[] = Array.isArray(comments) ? comments : [];
    const first = all[0];
    const last = all.at(-1);
    const state = property(thread, "isResolved") === true ? "resolved" : "OPEN";
    const outdated = property(thread, "isOutdated") === true ? " (outdated)" : "";
    const line = property(thread, "line") ?? property(thread, "originalLine");
    const where = `${text(property(thread, "path"))}:${text(line)}`;
    console.log(`${text(property(thread, "id"))}  ${state}  ${where}${outdated}`);
    console.log(`  opened by ${author(first)}: ${firstLine(property(first, "body"))}`);
    if (all.length > 1) {
      console.log(`  last reply by ${author(last)}: ${firstLine(property(last, "body"))}`);
    }
  }
}

function resolveThread(thread: string, reply: string): void {
  graphql(
    `
      mutation ($thread: ID!, $body: String!) {
        addPullRequestReviewThreadReply(
          input: { pullRequestReviewThreadId: $thread, body: $body }
        ) {
          comment {
            id
          }
        }
        resolveReviewThread(input: { threadId: $thread }) {
          thread {
            isResolved
          }
        }
      }
    `,
    { thread, body: reply },
  );
  console.log(`Replied to and resolved ${thread}.`);
}

function ownerAndName(): { owner: string; name: string } {
  const [owner, name] = execFileSync(
    "gh",
    ["repo", "view", "--json", "owner,name", "--jq", '.owner.login + " " + .name'],
    { encoding: "utf8" },
  )
    .trim()
    .split(" ");
  if (owner === undefined || name === undefined) throw new Error("Could not read the repository.");
  return { owner, name };
}

function graphql(query: string, variables: Record<string, string | number>): unknown {
  const args = ["api", "graphql", "-f", `query=${query}`];
  for (const [key, value] of Object.entries(variables)) {
    args.push(typeof value === "number" ? "-F" : "-f", `${key}=${String(value)}`);
  }
  const response: unknown = JSON.parse(execFileSync("gh", args, { encoding: "utf8" }));
  return property(response, "data");
}

function author(comment: unknown): string {
  return text(property(property(comment, "author"), "login"));
}

function firstLine(value: unknown): string {
  const line = text(value).split(/\r?\n/, 1)[0] ?? "";
  return line.length > 100 ? `${line.slice(0, 100)}…` : line;
}

function text(value: unknown): string {
  return typeof value === "string" || typeof value === "number" ? String(value) : "?";
}

// An own property of a parsed JSON value, without trusting its shape.
function property(value: unknown, key: string): unknown {
  if (typeof value !== "object" || value === null) {
    return undefined;
  }
  const found: unknown = Object.getOwnPropertyDescriptor(value, key)?.value;
  return found;
}
