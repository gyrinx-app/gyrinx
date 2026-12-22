document.addEventListener("DOMContentLoaded", () => {
    const example = document.querySelector("[data-wrapped-sample]");
    const message = document.getElementById("id_message");
    if (!example || !message) return;
    const fields = JSON.parse(example.dataset.wrappedSample);
    const preview = () => {
        example.textContent = message.value.replace(
            /\{([a-z_]+)\}/g,
            (token, name) =>
                Object.hasOwn(fields, name) ? fields[name] : token,
        );
    };
    message.addEventListener("input", preview);
    preview();
});
