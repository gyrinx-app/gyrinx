// Shared workflow modules can live beside the island entry points. Include
// new directories automatically so moving a command cannot hide it from CI.
export function isFrontendSource(path) {
    return (
        /^n26\/frontend\/(?!generated\/|tooling\/|test\/).+\.tsx?$/.test(
            path,
        ) && !/\.(test|spec|d)\.tsx?$/.test(path)
    );
}
