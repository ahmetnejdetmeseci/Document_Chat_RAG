import { existsSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { loadEnvFile } from "node:process";

const workspaceEnv = fileURLToPath(new URL("../.env", import.meta.url));
if (existsSync(workspaceEnv)) loadEnvFile(workspaceEnv);

export default {poweredByHeader: false};
