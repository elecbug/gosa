import { build } from "esbuild";
import { readFile, writeFile } from "node:fs/promises";

const out = "../gosa/web/static/styled-editor";
const result = await build({
  entryPoints: ["editor.js"],
  bundle: true,
  minify: true,
  format: "esm",
  metafile: true,
  outfile: out + ".js",
  legalComments: "inline",
  banner: { js: "/* Third-party notices: styled-editor.LICENSE.txt */" },
});
const packages = new Set(
  Object.keys(result.metafile.inputs)
    .map((path) => path.match(/^node_modules\/((?:@[^/]+\/)?[^/]+)\//)?.[1])
    .filter(Boolean),
);
const notices = [];
for (const name of [...packages].sort()) {
  notices.push(
    name +
      "\n\n" +
      (await readFile("node_modules/" + name + "/LICENSE", "utf8")),
  );
}
await writeFile(out + ".LICENSE.txt", notices.join("\n\n"));
