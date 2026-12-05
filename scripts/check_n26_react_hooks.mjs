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
                parserOpts: { plugins: ["typescript", "jsx"] },
            },
        },
    },
    plugins: { "react-hooks": reactHooks },
    rules: {
        "react-hooks/rules-of-hooks": "error",
        "react-hooks/exhaustive-deps": "error",
    },
};

export function scanHooks(path, content) {
    return linter.verify(content, config, { filename: path }).map((message) => {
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
