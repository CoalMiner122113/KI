import { cp } from "node:fs/promises";
import { join } from "node:path";
import { build } from "esbuild";

const output = process.argv[2] ?? "dist";
await cp("public", join(output, "public"), { recursive: true });
await build({
  entryPoints: ["app/main.tsx"],
  bundle: true,
  minify: true,
  target: "es2022",
  loader: { ".woff2": "file" },
  assetNames: "fonts/[name]",
  outfile: join(output, "public/app.js"),
});
await build({
  entryPoints: ["server.ts"],
  bundle: true,
  platform: "node",
  target: "node22.13",
  format: "esm",
  outfile: join(output, "server.mjs"),
});
