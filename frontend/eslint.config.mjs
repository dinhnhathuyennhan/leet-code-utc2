import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";

// Chặn JSDoc "mồ côi": một khối comment nằm sát ngay trên một khối JSDoc khác (không có
// dòng trống giữa) thì khối trên không còn gắn với symbol nào, thường do chèn helper (kèm
// doc của nó) vào giữa doc có sẵn và hàm của doc đó. Thay cho src/test/orphan-jsdoc.test.ts.
const localRules = {
  rules: {
    "no-orphan-jsdoc": {
      meta: {
        type: "problem",
        schema: [],
        messages: {
          orphan:
            "Khối comment này nằm sát ngay trên một khối JSDoc khác nên không còn gắn với symbol nào. Hãy thêm dòng trống hoặc gộp hai khối.",
        },
      },
      create(context) {
        const sourceCode = context.sourceCode;
        return {
          Program() {
            const blocks = sourceCode
              .getAllComments()
              .filter((c) => c.type === "Block");
            for (let i = 0; i < blocks.length - 1; i++) {
              const upper = blocks[i];
              const lower = blocks[i + 1];
              const stacked =
                lower.value.startsWith("*") &&
                lower.loc.start.line === upper.loc.end.line + 1 &&
                sourceCode.text.slice(upper.range[1], lower.range[0]).trim() ===
                  "";
              if (stacked)
                context.report({ loc: upper.loc, messageId: "orphan" });
            }
          },
        };
      },
    },
  },
};

const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  {
    files: ["src/**/*.{ts,tsx}"],
    plugins: { local: localRules },
    rules: { "local/no-orphan-jsdoc": "error" },
  },
  // Override default ignores of eslint-config-next.
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
    // Kết quả do Playwright sinh ra (báo cáo HTML chứa JS đã minify, trace, ảnh chụp).
    "playwright-report/**",
    "test-results/**",
    "blob-report/**",
  ]),
]);

export default eslintConfig;
