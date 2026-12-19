// Load the editor media declared by the page once, in dependency order.
const scripts = new Map<string, Promise<void>>();

export async function loadEditor(urls: string[] = []) {
    for (const src of urls) {
        const url = new URL(src, location.href);
        if (url.origin !== location.origin) throw new Error();
        if (!scripts.has(url.href)) {
            const ready = new Promise<void>((resolve, reject) => {
                const script = document.createElement("script");
                script.src = url.href;
                script.onload = () => resolve();
                script.onerror = () => {
                    script.remove();
                    scripts.delete(url.href);
                    reject(new Error());
                };
                document.head.appendChild(script);
            });
            scripts.set(url.href, ready);
        }
        await scripts.get(url.href);
    }
}
