document.addEventListener("DOMContentLoaded", () => {
    const builder = document.querySelector("[data-rule-builder]");
    if (!builder) return;

    const spec = document.getElementById("id_spec");
    const kind = document.getElementById("id_kind");
    const version = document.getElementById("id_form_version");
    const section = document.getElementById("id_section");
    if (!spec?.dataset.cellsUrl || !kind || !version || !section) return;

    const status = builder.querySelector("[data-builder-status]");
    const button = builder.querySelector("[data-build-rule]");
    const field = name => builder.querySelector(`[data-field="${name}"]`);
    const rowFields = ["row", "other-row", "sum-row"];
    const columnFields = ["column", "other-column", "sum-column"];
    let request;
    let cells;
    builder.hidden = false;

    function options(names, entries, key) {
        for (const name of names) {
            const select = field(name);
            const previous = select.value;
            select.replaceChildren(new Option("Tanlang", ""));
            for (const entry of entries) {
                const value = entry[key];
                const label = entry.title_uz ? `${value} · ${entry.title_uz}` : value;
                select.add(new Option(label, value));
            }
            select.value = entries.some(entry => entry[key] === previous) ? previous : "";
        }
    }

    function showInputs() {
        button.disabled = true;
        for (const label of builder.querySelectorAll("[data-kind]")) {
            label.hidden = !label.dataset.kind.split(" ").includes(kind.value);
        }
        if (!["check", "required", "calc"].includes(kind.value)) {
            status.textContent = "Bu turdagi qoida uchun quyidagi EL JSON maydonidan foydalaning.";
            return;
        }
        if (!version.value || !section.value) {
            status.textContent = "Kataklar ro‘yxatini olish uchun versiya va bo‘limni tanlang.";
            return;
        }
        if (!cells) return;

        const rows = cells.rows.filter(row => row.kind === "fixed" && row.code === row.code.trim()
            && !["all", "*"].includes(row.code) && !row.code.endsWith("*")
            && !/^\d+\s*[-÷]\s*\d+$/.test(row.code));
        const columns = cells.columns.filter(column => /^g[0-9]+$/.test(column.key)
            && (kind.value === "required" || column.value_type === "number"));
        options(rowFields, rows, "code");
        options(columnFields, columns, "key");
        button.disabled = !rows.length || !columns.length;
        status.textContent = button.disabled
            ? "Tanlangan qoida uchun mos satr yoki ustun topilmadi."
            : cells.more_rows
                ? "Ro‘yxatda dastlabki 500 satr bor. Qolgan satrlar uchun EL JSON maydonidan foydalaning."
                : kind.value === "calc"
                    ? "Asosiy katakka ikkinchi va qo‘shiladigan katak qiymatlari yig‘indisi yoziladi."
                    : "Kataklarni tanlang va hosil bo‘lgan JSON’ni saqlashdan avval tekshiring.";
    }

    async function loadCells() {
        request?.abort();
        cells = null;
        options(rowFields, [], "code");
        options(columnFields, [], "key");
        showInputs();
        if (!version.value || !section.value || !["check", "required", "calc"].includes(kind.value)) return;

        const currentRequest = new AbortController();
        request = currentRequest;
        const url = new URL(spec.dataset.cellsUrl, window.location.href);
        url.search = new URLSearchParams({version: version.value, section: section.value});
        status.textContent = "Kataklar yuklanmoqda…";
        try {
            const response = await fetch(url, {signal: currentRequest.signal});
            if (!response.ok) throw new Error("Kataklar mavjud emas");
            const result = await response.json();
            if (currentRequest.signal.aborted) return;
            cells = result;
            showInputs();
        } catch {
            if (!currentRequest.signal.aborted) {
                status.textContent = "Kataklar yuklanmadi. Bo‘lim tanlangan draft versiyaga tegishli ekanini tekshiring.";
            }
        }
    }

    function selectedCell(prefix = "") {
        const r = field(`${prefix}row`).value;
        const c = field(`${prefix}column`).value;
        return r && c ? {r, c} : null;
    }

    button.addEventListener("click", () => {
        const target = selectedCell();
        const other = selectedCell("other-");
        const addend = selectedCell("sum-");
        let result;
        if (target && kind.value === "required") result = {target};
        if (target && other && kind.value === "check") result = {left: target, op: field("operator").value, right: other};
        if (target && other && addend && kind.value === "calc") {
            if ([other, addend].some(cell => cell.r === target.r && cell.c === target.c)) {
                status.textContent = "Natija katagi yig‘indining manbasi bo‘la olmaydi.";
                return;
            }
            result = {target, value: [other, addend]};
        }
        if (!result) {
            status.textContent = "Qoida uchun barcha kataklarni tanlang.";
            return;
        }
        const existing = spec.value.trim();
        if (existing && existing !== "null" && !window.confirm("Joriy JSON mazmunini almashtirasizmi?")) return;
        spec.value = JSON.stringify(result, null, 2);
        spec.dispatchEvent(new Event("input", {bubbles: true}));
        status.textContent = "JSON tayyor. O‘zgarishni qo‘llash uchun formani saqlang.";
    });

    const jquery = window.django?.jQuery;
    if (jquery) {
        jquery([version, section]).on("change", loadCells);
    } else {
        [version, section].forEach(select => select.addEventListener("change", loadCells));
    }
    kind.addEventListener("change", () => cells ? showInputs() : loadCells());
    loadCells();
});
