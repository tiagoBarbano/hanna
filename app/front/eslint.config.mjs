import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTs from "eslint-config-next/typescript";
import prettier from "eslint-config-prettier";

// Regras de referência do standard frontend (nextjs-typescript.md §10.1).
// `import/no-default-export` (Warn) fica suspenso: eslint-plugin-import
// ainda não suporta ESLint 10 (peer ^9); registrado no relatório do passo 1.
const eslintConfig = defineConfig([
  ...nextVitals,
  ...nextTs,
  prettier,
  {
    rules: {
      "@typescript-eslint/no-explicit-any": "error",
      "react-hooks/exhaustive-deps": "error",
      "no-console": "warn",
    },
  },
  {
    // Regras que exigem informação de tipo (standard §10.1): apenas
    // arquivos TypeScript do projeto (eslint.config.mjs fica fora).
    files: ["src/**/*.{ts,tsx}"],
    languageOptions: {
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
    rules: {
      "@typescript-eslint/no-floating-promises": "error",
    },
  },
  globalIgnores([
    // Default ignores of eslint-config-next:
    ".next/**",
    "out/**",
    "build/**",
    "next-env.d.ts",
  ]),
]);

export default eslintConfig;
