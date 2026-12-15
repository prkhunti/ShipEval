// Refuse host installs/builds — ShipEval is Docker-only.
const fs = require("fs");

const inDocker =
  process.env.SHIPEVAL_IN_DOCKER === "1" || fs.existsSync("/.dockerenv");

if (!inDocker) {
  process.stderr.write(
    "error: dashboard npm scripts must run inside the ShipEval Docker stack.\n" +
      "       Use `make dev` or `make up` — host execution is not supported.\n",
  );
  process.exit(1);
}
