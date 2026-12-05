import { parseForESLint } from "@babel/eslint-parser";
import { Linter } from "eslint";
import reactHooks from "eslint-plugin-react-hooks";

const linter = new Linter();
const config = {
    files: ["**/*.{ts,tsx}"],
    linterOptions: { noInlineConfig: true },
    languageOptions: {
        parser: { parseForESLint },
        parserOptions: {
            requireConfigFile: false,
            babelOptions: {
                babelrc: false,
                configFile: false,
                parserOpts: { plugins: ["typescript"] },
            },
        },
    },
    plugins: { "react-hooks": reactHooks },
    rules: {
        "react-hooks/rules-of-hooks": "error",
        "react-hooks/exhaustive-deps": "error",
    },
};

const tsxConfig = {
    files: ["**/*.tsx"],
    languageOptions: {
        parserOptions: {
            babelOptions: { parserOpts: { plugins: ["typescript", "jsx"] } },
        },
    },
};
const configs = [config, tsxConfig];

export function scanHooks(path, content) {
    return linter
        .verify(content, configs, { filename: path })
        .map((message) => {
            if (message.fatal || !message.ruleId)
                throw new Error(
                    `Cannot lint ${path}:${message.line}: ${message.message}`,
                );
            return {
                rule:
                    message.ruleId === "react-hooks/rules-of-hooks"
                        ? "hook-order"
                        : "hook-deps",
                line: message.line,
                message: message.message,
            };
        });
}
