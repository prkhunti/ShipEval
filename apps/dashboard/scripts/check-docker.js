// Refuse host installs/builds — SentinelEval is Docker-only.
const fs = require("fs");

const inDocker =
  process.env.SENTINEL_IN_DOCKER === "1" || fs.existsSync("/.dockerenv");

if (!inDocker) {
  process.stderr.write(
    "error: dashboard npm scripts must run inside the SentinelEval Docker stack.\n" +
      "       Use `make dev` or `make up` — host execution is not supported.\n",
  );
  process.exit(1);
}
