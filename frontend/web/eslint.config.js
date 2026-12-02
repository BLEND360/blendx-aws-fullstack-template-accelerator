import js from "@eslint/js";
import prettier from "eslint-config-prettier";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist", "node_modules", ".vite", "coverage"] },
  js.configs.recommended,
  tseslint.configs.recommended,
  {
    // Only the two rules that catch real bugs. The React Compiler rules in react-hooks' "recommended"
    // (setState in effects, refs during render) flag patterns this app uses on purpose and would reshape
    // sign-in and chat state; they are left out until those are reviewed on their own.
    plugins: { "react-hooks": reactHooks },
    rules: {
      "react-hooks/rules-of-hooks": "error",
      "react-hooks/exhaustive-deps": "warn",
    },
  },
  {
    languageOptions: { globals: { ...globals.browser, ...globals.node } },
    rules: {
      // An underscore marks a parameter or binding that is required by a signature and intentionally unused.
      "@typescript-eslint/no-unused-vars": ["error", { argsIgnorePattern: "^_", varsIgnorePattern: "^_" }],
    },
  },
  // Last, so Prettier owns formatting and ESLint never disputes it.
  prettier,
);
