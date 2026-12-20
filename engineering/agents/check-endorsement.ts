// Reports whether an issue is endorsed by the owner. Exits 0 if endorsed,
// 1 if not, 2 on a usage or GitHub error. Rationale: decision 0011.
//
// Usage, from the repository folder:
//   git show origin/main:engineering/agents/check-endorsement.ts | node --input-type=module-typescript - <n>
import { execFileSync } from "node:child_process";

const LABEL = "requirement-approved";

const QUERY = `
query($owner: String!, $repo: String!, $number: Int!) {
  repository(owner: $owner, name: $repo) {
    owner { login }
    issue(number: $number) {
      lastEditedAt
      labels(first: 100) { nodes { name } }
      timelineItems(itemTypes: [LABELED_EVENT], last: 100) {
        nodes { ... on LabeledEvent { createdAt actor { login } label { name } } }
      }
    }
  }
}`;

// Flattens the response to one tab-separated line:
// owner, has label, last edited at, last labeller, last labelled at.
const JQ = `
.data.repository as $repo
| $repo.issue as $issue
| ([$issue.timelineItems.nodes[] | select(.label.name == "${LABEL}")] | last) as $event
| [
    $repo.owner.login,
    ([$issue.labels.nodes[].name] | index("${LABEL}") != null),
    ($issue.lastEditedAt // ""),
    ($event.actor.login // ""),
    ($event.createdAt // "")
  ]
| @tsv`;

function fail(message: string): never {
  console.error(message);
  process.exit(2);
}

const number = process.argv[2] ?? "";
if (!/^[1-9]\d*$/.test(number)) {
  fail("Usage: check-endorsement <issue number>");
}

let output: string;
try {
  output = execFileSync(
    "gh",
    [
      "api",
      "graphql",
      "-F",
      "owner={owner}",
      "-F",
      "repo={repo}",
      "-F",
      `number=${number}`,
      "-f",
      `query=${QUERY}`,
      "--jq",
      JQ,
    ],
    { encoding: "utf8", stdio: ["ignore", "pipe", "inherit"] },
  );
} catch {
  fail(`Could not read issue #${number} from GitHub.`);
}

const [owner = "", hasLabel = "", editedAt = "", labeller = "", labelledAt = ""] = output
  .trim()
  .split("\t");

function verdict(): [boolean, string] {
  if (hasLabel !== "true") {
    return [false, `the issue does not have the ${LABEL} label`];
  }
  if (labeller !== owner) {
    return [
      false,
      `the label was last added by ${labeller || "an unknown account"}, not the owner (${owner})`,
    ];
  }
  // A body edit in the same second as the label counts as after it.
  if (editedAt !== "" && Date.parse(labelledAt) <= Date.parse(editedAt)) {
    return [
      false,
      `the body was edited at ${editedAt}, after the label was added at ${labelledAt}`,
    ];
  }
  return [
    true,
    `the owner (${owner}) added the label at ${labelledAt}; body last edited at ${editedAt || "never"}`,
  ];
}

const [endorsed, reason] = verdict();
console.log(`#${number} ${endorsed ? "ENDORSED" : "UNENDORSED"}: ${reason}`);
process.exit(endorsed ? 0 : 1);
