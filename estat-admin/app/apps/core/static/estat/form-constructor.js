(() => {
    const byId = id => document.getElementById(id);
    const config = JSON.parse(byId("fc-config").textContent);
    const {access, choices} = config;
    const language = byId("fc-language");
    const canvas = byId("fc-canvas");
    const inspector = byId("fc-inspector");
    const save = byId("fc-save");
    const PAGE_SIZE = 50;
    let mode, data, stamp, selected, dirty = false, preview = false, busy = false, page = 0;
    let canvasFrame = 0;
    let sections = config.sections.map(section => ({...section, id: String(section.id)}));

    function element(tag, text, className) {
        const node = document.createElement(tag);
        if (text != null) node.textContent = text;
        if (className) node.className = className;
        return node;
    }

    function button(text, action, className) {
        const node = element("button", text, className);
        node.type = "button";
        node.addEventListener("click", action);
        return node;
    }

    function message(text, error = false) {
        const node = byId("fc-message");
        node.textContent = text;
        node.classList.toggle("fc-error", error);
    }

    function updateSave() {
        save.hidden = !config.editable;
        save.disabled = busy || !dirty;
        if (dirty && !busy) message("Saqlanmagan o'zgarishlar");
    }

    function changed(redraw = false) {
        dirty = true;
        updateSave();
        if (redraw) render();
        else if (!canvasFrame) {
            canvasFrame = requestAnimationFrame(() => {
                canvasFrame = 0;
                renderCanvas();
            });
        }
    }

    function plain(value) {
        return String(value ?? "").replace(/<br\s*\/?>/gi, " ").replace(/<[^>]*>/g, "");
    }

    function label(item, field = "title", fallback = "") {
        return plain(item?.[field + "_" + language.value] || item?.[field + "_uz"] || fallback);
    }

    function option(value, text) {
        return [value, text];
    }

    function selectInput(options, value) {
        const control = element("select");
        for (const [key, title] of options) control.add(new Option(title, key));
        control.value = value ?? "";
        return control;
    }

    function field(parent, text, object, key, settings = {}) {
        const wrapper = element("label", null, "fc-field");
        wrapper.append(element("span", text));
        let input;
        if (settings.options) input = selectInput(settings.options, object[key]);
        else if (settings.json || settings.multiline) input = element("textarea");
        else {
            input = element("input");
            input.type = settings.type || "text";
        }
        input.disabled = !!settings.disabled;
        if (input.type === "checkbox") input.checked = !!object[key];
        else if (!settings.options) input.value = settings.json
            ? JSON.stringify(object[key] ?? {}, null, 2) : object[key] ?? "";
        if (settings.max) input.maxLength = settings.max;
        if (settings.min != null) input.min = settings.min;
        const change = () => {
            let value = input.type === "checkbox" ? input.checked : input.value;
            if (settings.json) {
                try {
                    value = JSON.parse(value);
                    if (!value || Array.isArray(value) || typeof value !== "object") throw new Error();
                    input.setCustomValidity("");
                } catch {
                    input.setCustomValidity("JSON obyektini kiriting.");
                    input.reportValidity();
                    return;
                }
            } else if (input.type === "number") value = value === "" ? null : Number(value);
            object[key] = value;
            settings.after?.(value);
            changed(settings.redraw);
        };
        input.addEventListener(settings.json || settings.options || input.type === "checkbox" || settings.redraw
            ? "change" : "input", change);
        if (settings.json) input.addEventListener("input", () => input.setCustomValidity(""));
        wrapper.append(input);
        parent.append(wrapper);
        return input;
    }

    function details(parent, title) {
        const node = element("details");
        node.append(element("summary", title));
        parent.append(node);
        return node;
    }

    function titles(parent, obj, edit, prefix = "title", max = 500) {
        field(parent, "Nomi (UZ)", obj, prefix + "_uz", {disabled: !edit, max});
        const other = details(parent, "Tarjimalar");
        for (const lang of ["cyr", "ru", "kr", "en"]) {
            field(other, lang.toUpperCase(), obj, prefix + "_" + lang, {disabled: !edit, max});
        }
    }

    function can(group, item) {
        return access[group][item?.id ? "change" : "add"] && !preview;
    }

    function focus(group, item, extra) {
        if (!inspectorValid()) return;
        selected = {group, item, extra};
        render();
        if (window.matchMedia("(max-width: 720px)").matches) {
            byId("fc-inspector-title").focus({preventScroll: true});
            inspector.parentElement.scrollIntoView({block: "nearest"});
        }
    }

    function inspectorValid() {
        const invalid = inspector.querySelector(":invalid");
        if (!invalid) return true;
        invalid.reportValidity();
        return false;
    }

    function renderSections() {
        const nav = byId("fc-sections");
        nav.replaceChildren();
        for (const section of [...sections].sort((a, b) => a.order - b.order)) {
            const link = button("", () => load(section.id), "fc-section-link");
            link.append(element("small", section.code), element("span", plain(section.title_uz) || section.code));
            if (mode === section.id) link.setAttribute("aria-current", "true");
            nav.append(link);
        }
        byId("fc-section-add").hidden = !access.section.add;
        byId("fc-submit-rules").hidden = !(access.rules.view || access.rules.add);
        byId("fc-submit-rules").setAttribute("aria-pressed", String(mode === "submit"));
    }

    function navState(next) {
        const url = new URL(window.location.href);
        if (next && next !== "new") url.searchParams.set("section", next);
        else url.searchParams.delete("section");
        history.replaceState(null, "", url);
    }

    async function request(next, payload) {
        const url = new URL(config.url, window.location.href);
        url.searchParams.set("section", next);
        const response = await fetch(url, payload ? {
            method: "POST",
            headers: {
                "Content-Type": "application/json",
                "X-CSRFToken": document.querySelector("[name=csrfmiddlewaretoken]").value,
            },
            body: JSON.stringify(payload),
        } : {});
        const result = await response.json().catch(() => ({}));
        if (!response.ok || !result.data) {
            throw new Error(result.error || (response.status === 403
                ? "Bu amal uchun ruxsat yo'q." : "So'rov bajarilmadi. Sahifani yangilang."));
        }
        return result;
    }

    async function load(next) {
        if (busy || ((dirty || !inspectorValid()) && !window.confirm("Saqlanmagan o'zgarishlar bekor qilinsinmi?"))) return;
        busy = true;
        updateSave();
        message("Yuklanmoqda...");
        try {
            const result = await request(next);
            data = result.data;
            stamp = result.revision;
            mode = next;
            page = 0;
            dirty = false;
            if (next === "new") {
                let number = sections.length + 1;
                while (sections.some(section => section.code === "bolim_" + number)) number++;
                data.section = {code: "bolim_" + number, title_uz: "", kind: "fixed",
                    order: Math.max(0, ...sections.map(section => section.order)) + 1, layout: {}, is_submittable: false};
                dirty = true;
            }
            selected = {group: next === "submit" ? "rules-list" : "section"};
            navState(next);
            render();
            message(config.editable ? "" : "Faqat ko'rish");
        } catch (error) {
            message(error.message, true);
        } finally {
            busy = false;
            if (save.disabled && dirty) save.disabled = false;
        }
    }

    save.addEventListener("click", async () => {
        if (!data || busy || !dirty) return;
        if (!inspectorValid()) return;
        busy = true;
        byId("form-constructor").inert = true;
        updateSave();
        message("Saqlanmoqda...");
        try {
            const result = await request(mode, {...data, revision: stamp});
            data = result.data;
            stamp = result.revision;
            dirty = false;
            if (data.section) {
                const {id, title_uz, code, order} = data.section;
                const meta = sections.find(section => section.id === id);
                if (meta) Object.assign(meta, {title_uz, code, order});
                else sections.push({id, title_uz, code, order});
                mode = id;
                navState(id);
            }
            selected = {group: mode === "submit" ? "rules-list" : "section"};
            render();
            message("Saqlandi");
        } catch (error) {
            message(error.message, true);
        } finally {
            busy = false;
            byId("form-constructor").inert = false;
            save.disabled = !dirty;
        }
    });

    function rowsSorted() {
        return [...data.rows].sort((a, b) => a.order - b.order);
    }
    function columnsSorted(scope = "row") {
        return data.columns.filter(col => col.scope === scope).sort((a, b) => a.number - b.number);
    }

    function generatedBody() {
        return rowsSorted().map(row => ({
            [row.kind === "template" ? "template" : "row"]: row.code,
            ...(row.has_children ? {children: true} : {}),
            cells: [
                {text_uz: row.title_uz || row.code, _rowTitle: true},
                ...columnsSorted().map(col => ({column: col.key})),
            ],
        }));
    }

    function generatedHeader() {
        return [[{text_uz: "Ko'rsatkich"}, ...columnsSorted().map(col => ({
            ...Object.fromEntries(["uz", "cyr", "ru", "kr", "en"].map(lang => ["text_" + lang, col["title_" + lang]])),
            text_uz: col.title_uz || col.key,
            _column: col,
        }))]];
    }

    function putCell(tr, spec, tag, row, meta, columns) {
        const td = element(tag);
        td.colSpan = spec.colspan || 1;
        td.rowSpan = spec.rowspan || 1;
        const column = columns.get(spec.column);
        const override = row?.cells?.[column?.key] || {};
        const mode = override.mode || column?.mode;
        const type = override.value_type || column?.value_type;
        if (column) {
            td.classList.add("fc-cell", "fc-mode-" + mode);
            if (preview) {
                if (mode === "closed") td.textContent = "×";
                else if (column.role === "row_code" && row?.kind === "fixed") td.textContent = row.code;
                else {
                    const input = element("input");
                    input.type = {number: "number", date: "date", bool: "checkbox"}[type] || "text";
                    input.disabled = mode !== "editable";
                    if (type === "bool") input.checked = [true, 1, "1", "true"].includes(override.default);
                    else input.value = override.default ?? "";
                    input.required = override.is_required ?? column.is_required;
                    if (type === "number") input.step = "any";
                    input.setAttribute("aria-label", (row?.code || "") + " " + label(column, "title", column.key));
                    td.append(input);
                }
            } else {
                const node = button(mode === "closed" ? "×" : column.key, () =>
                    focus("cell", row, {column, spec, ...meta}), "fc-cell-button");
                node.title = choices.mode.find(([key]) => key === mode)?.[1] || mode;
                node.setAttribute("aria-label", (row?.code || "") + " " + column.key + " " + node.title);
                td.append(node);
            }
        } else {
            const text = spec._rowTitle ? label(row, "title", row.code) : label(spec, "text");
            if (preview) td.textContent = text;
            else {
                const action = spec._column ? () => focus("columns", spec._column)
                    : spec._rowTitle ? () => focus("rows", row)
                    : () => focus("layout-cell", spec, meta);
                td.append(button(text || "·", action, "fc-cell-button"));
            }
            if (spec._rowTitle) td.style.paddingInlineStart = (8 + (row.level || 0) * 12) + "px";
        }
        tr.append(td);
    }

    function renderCanvas() {
        if (!data) return;
        if (canvasFrame) {
            cancelAnimationFrame(canvasFrame);
            canvasFrame = 0;
        }
        const {section} = data;
        const actions = byId("fc-actions");
        const paging = byId("fc-paging");
        const top = canvas.scrollTop;
        const left = canvas.scrollLeft;
        const dropdownOpen = actions.querySelector("details")?.open;
        byId("fc-title").textContent = section ? label(section, "title", section.code) : "Yakuniy qoidalar";
        byId("fc-meta").textContent = section
            ? data.rows.length + " satr · " + data.columns.length + " ustun · " + data.rules.length + " qoida"
            : "Hisobot yuborilganda ishlaydi";
        canvas.replaceChildren();
        actions.replaceChildren();
        paging.replaceChildren();
        if (!section) {
            renderRuleList(canvas);
            return;
        }
        if (!preview) {
            if (access.rows.add && (!section.layout.body?.length || can("section", section))) {
                actions.append(button("+ Satr", addRow, "fc-add"));
            }
            if (access.columns.add) actions.append(button("+ Ustun", addColumn, "fc-add"));
            if (access.rules.view || access.rules.add) actions.append(button("Qoidalar", () => focus("rules-list")));
            const more = details(actions, "Sozlamalar");
            more.className = "fc-more";
            more.open = !!dropdownOpen;
            const menu = element("div", null, "fc-more-menu");
            const show = (name, group) => menu.append(button(name, () => {
                more.open = false;
                focus(group);
            }));
            show("Bo'lim", "section");
            show("Satrlar", "rows-list");
            show("Ustunlar", "columns-list");
            if (can("section", section)) show("Maket", "layout");
            more.append(menu);
        }
        const columns = new Map(columnsSorted().map(col => [col.key, col]));
        const header = section.layout?.header?.length ? section.layout.header : generatedHeader();
        const customBody = section.layout?.body?.length ? section.layout.body : null;
        const body = customBody || generatedBody();
        const table = element("table", null, "fc-table");
        const thead = table.createTHead();
        for (const cells of header) {
            const tr = thead.insertRow();
            for (const spec of cells) putCell(tr, spec, "th", null, {cells, band: "header"}, columns);
        }
        const tbody = table.createTBody();
        // A custom rowspan can cross a page boundary, so imported layouts use a continuous preview.
        const visible = customBody ? body : body.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);
        const rows = new Map(data.rows.map(row => [row.code, row]));
        for (const entry of visible) {
            const row = rows.get(String(entry.row ?? entry.template));
            drawBodyRow(tbody, entry, row, columns);
        }
        if (!preview) {
            const th = element("th", "Satr", "fc-row-id");
            th.rowSpan = Math.max(1, header.length);
            thead.rows[0].prepend(th);
        }
        canvas.append(table);
        if (preview && section.kind === "dynamic") {
            const template = body.find(entry => rows.get(String(entry.template))?.kind === "template");
            if (template) {
                const row = rows.get(String(template.template));
                canvas.append(button("+ Sinov satri", () => drawBodyRow(tbody, template, row, columns), "fc-demo-row"));
            }
        }
        if (!body.length) canvas.append(element("p", "Jadval ko'rinishi uchun satr qo'shing.", "fc-empty"));
        if (!customBody && body.length > PAGE_SIZE) {
            const movePage = offset => {
                page += offset;
                canvas.scrollTop = 0;
                renderCanvas();
            };
            const previous = button("Oldingi", () => movePage(-1));
            const next = button("Keyingi", () => movePage(1));
            previous.disabled = page === 0;
            next.disabled = (page + 1) * PAGE_SIZE >= body.length;
            paging.append(previous, element("span", (page + 1) + " / " + Math.ceil(body.length / PAGE_SIZE)), next);
        }
        canvas.scrollTop = top;
        canvas.scrollLeft = left;
    }

    function drawBodyRow(tbody, entry, row, columns) {
        const tr = tbody.insertRow();
        if (!preview) {
            const td = element("td", null, "fc-row-id");
            td.append(button(row?.code || "Matn", () => row ? focus("rows", row)
                : focus("layout-band", entry, {band: "body"})));
            tr.append(td);
        }
        const cells = entry.cells || [];
        for (const spec of cells) putCell(tr, spec, "td", row, {cells, band: "body"}, columns);
    }

    function addRow() {
        if (!inspectorValid()) return;
        const kind = data.section.kind === "dynamic" ? "template" : "fixed";
        let index = kind === "template" ? 1 : 101;
        const code = () => (kind === "template" ? "t" : "") + index;
        while (data.rows.some(row => row.code === code())) index++;
        const row = {code: code(), kind, order: Math.max(0, ...data.rows.map(row => row.order)) + 1,
            title_uz: "", level: 0, has_children: false, cells: {}};
        data.rows.push(row);
        if (data.section.layout.body?.length) {
            data.section.layout.body.push({
                [kind === "template" ? "template" : "row"]: row.code,
                cells: [{text_uz: ""}, ...columnsSorted().map(col => ({column: col.key}))],
            });
        }
        dirty = true;
        focus("rows", row);
    }

    function addColumn() {
        if (!inspectorValid()) return;
        let number = Math.max(0, ...data.columns.map(column => column.number)) + 1;
        while (data.columns.some(column => column.key === "g" + number)) number++;
        const column = {key: "g" + number, number, scope: "row", role: "value",
            title_uz: "", value_type: "number", mode: "editable", is_required: false};
        data.columns.push(column);
        dirty = true;
        focus("columns", column);
    }

    function addRule() {
        if (!inspectorValid()) return;
        const rule = {kind: "check", severity: "error", is_active: true, needs_comment: false,
            order: Math.max(0, ...data.rules.map(rule => rule.order)) + 1, spec: {}};
        data.rules.push(rule);
        dirty = true;
        focus("rules", rule);
    }

    function remove(group, item) {
        if (!window.confirm("Bu yozuv o'chirilsinmi?")) return;
        if (group === "rows" && data.section.layout.body?.some(entry =>
            String(entry.row ?? entry.template) === item.code) && !can("section", data.section)) {
            message("Maketdagi satrni o'chirish uchun bo'limni tahrirlash ruxsati kerak.", true);
            return;
        }
        if (group === "rows" && data.section.layout.body) {
            data.section.layout.body = data.section.layout.body.filter(entry =>
                String(entry.row ?? entry.template) !== item.code);
        }
        if (group === "columns") {
            const references = (data.section.layout.body || []).some(entry =>
                (entry.cells || []).some(cell => item.scope === "row" && cell.column === item.key));
            if (references) {
                message("Ustun maketda ishlatilgan. Avval maketdagi havolalarni olib tashlang.", true);
                return;
            }
            if (!data.columns.some(col => col !== item && col.key === item.key)) {
                for (const row of data.rows) delete row.cells[item.key];
            }
        }
        data[group].splice(data[group].indexOf(item), 1);
        dirty = true;
        page = 0;
        focus(group + "-list");
    }

    function identityChange(group, old, value) {
        if (group === "rows") {
            for (const entry of data.section.layout.body || []) {
                for (const attr of ["row", "template"]) if (entry[attr] === old) entry[attr] = value;
            }
        } else {
            for (const entry of data.section.layout.body || []) {
                for (const cell of entry.cells || []) if (cell.column === old) cell.column = value;
            }
            for (const row of data.rows) {
                if (Object.hasOwn(row.cells, old)) {
                    row.cells[value] = row.cells[old];
                    delete row.cells[old];
                }
            }
        }
    }

    function renderEntity(group, item) {
        const edit = can(group, item);
        const opts = {disabled: !edit};
        const isRow = group === "rows";
        const key = isRow ? "code" : "key";
        const original = item[key];
        titles(inspector, item, edit);
        if (!isRow) {
            field(inspector, "Qiymat turi", item, "value_type", {...opts, options: choices.value_type, redraw: true});
            if (item.value_type === "code") field(inspector, "Klassifikator", item, "code_group",
                {...opts, options: [["", "Tanlang"], ...config.codeGroups]});
            field(inspector, "Majburiy", item, "is_required", {...opts, type: "checkbox"});
        }
        const advanced = details(inspector, "Qo'shimcha sozlamalar");
        field(advanced, isRow ? "Satr kodi" : "Ustun kaliti", item, key, {disabled: !edit || !!item.id,
            redraw: true, after: value => identityChange(group, original, value)});
        if (isRow) {
            field(advanced, "Tartib", item, "order", {...opts, type: "number"});
            field(advanced, "Chekinish", item, "level", {...opts, type: "number"});
            field(advanced, "Turi", item, "kind", {...opts, options: choices.rows_kind,
                disabled: !!item.id || !!data.section.layout.body?.length || !edit});
            field(advanced, "Ichki satrlar", item, "has_children", {...opts, type: "checkbox", after: value => {
                for (const entry of data.section.layout.body || []) {
                    if (String(entry.row ?? entry.template) === item.code) entry.children = value;
                }
            }});
        } else {
            field(advanced, "Raqam", item, "number", {...opts, type: "number"});
            field(advanced, "Qamrov", item, "scope", {...opts, options: choices.scope,
                disabled: !!item.id || !edit, redraw: true});
            field(advanced, "Vazifa", item, "role", {...opts, options: choices.role});
            field(advanced, "Rejim", item, "mode", {...opts, options: choices.mode});
            field(advanced, "Kasr xonalari", item, "precision", {...opts, type: "number"});
            field(advanced, "Birlik", item, "unit", {...opts, max: 64});
            const layout = data.section.layout;
            if (item.scope === "row" && layout.body?.length && can("section", data.section)) {
                const missing = layout.body.filter(entry => (entry.row != null || entry.template != null)
                    && !entry.cells.some(cell => cell.column === item.key));
                if (missing.length) inspector.append(button("Maket satrlariga joylash", () => {
                    for (const entry of missing) entry.cells.push({column: item.key});
                    if (layout.header?.length && missing.length === layout.body.filter(entry =>
                        entry.row != null || entry.template != null).length) {
                        layout.header[0].push({text_uz: item.title_uz || item.key, rowspan: layout.header.length});
                    }
                    changed(true);
                }));
            }
        }
        if (item.id ? access[group].delete && !preview : edit) {
            inspector.append(button("O'chirish", () => remove(group, item), "fc-danger"));
        }
    }

    function renderSection() {
        const section = data.section;
        const edit = can("section", section);
        const opts = {disabled: !edit};
        titles(inspector, section, edit);
        field(inspector, "Turi", section, "kind", {...opts, options: choices.section_kind});
        const metadata = details(inspector, "Qo'shimcha sozlamalar");
        field(metadata, "Bo'lim kodi", section, "code", {disabled: !edit || !!section.id, max: 64});
        field(metadata, "Tartib", section, "order", {...opts, type: "number"});
        for (const [key, name] of [["chapter_uz", "Bob (UZ)"], ["chapter_ru", "Bob (RU)"],
            ["paragraph_uz", "Paragraf (UZ)"], ["paragraph_ru", "Paragraf (RU)"]]) {
            field(metadata, name, section, key, {...opts, max: 255});
        }
        field(metadata, "Topshirish bo'limi", section, "is_submittable", {...opts, type: "checkbox"});
    }

    function renderCell(row, meta) {
        const {column, spec, cells} = meta;
        inspector.append(element("p", (row?.code || "") + " / " + column.key));
        if (row) {
            const edit = can("rows", row);
            const current = row.cells[column.key] || {};
            const update = () => {
                for (const key of ["mode", "value_type"]) if (current[key] === "") delete current[key];
                if (Object.keys(current).length) row.cells[column.key] = current;
                else delete row.cells[column.key];
            };
            field(inspector, "Katak rejimi", current, "mode",
                {options: [["", "Ustundan olinadi"], ...choices.mode], disabled: !edit, after: update});
            field(inspector, "Qiymat turi", current, "value_type",
                {options: [["", "Ustundan olinadi"], ...choices.value_type], disabled: !edit, after: update});
            field(details(inspector, "Katak parametrlari (JSON)"), "Sozlamalar", row.cells, column.key,
                {json: true, disabled: !edit, redraw: true});
        }
        inspector.append(button("Ustun sozlamalari", () => focus("columns", column)));
        if (data.section.layout.body?.some(entry => entry.cells === cells)) {
            inspector.append(button("Maketdagi katak", () => focus("layout-cell", spec, meta)));
        }
    }

    function renderLayout() {
        const layout = data.section.layout;
        inspector.append(element("p", "Katak matni va birlashtirish sozlamasi uchun jadvaldagi katakni tanlang."));
        if (!layout.header?.length && !layout.body?.length) {
            inspector.append(button("Jadvalni maketga aylantirish", () => {
                layout.header = generatedHeader().map(cells => cells.map(({_column, ...spec}) => spec));
                layout.body = generatedBody().map(entry => ({...entry, cells: entry.cells.map(spec => {
                    if (!spec._rowTitle) return spec;
                    const row = data.rows.find(row => row.code === (entry.row ?? entry.template));
                    return Object.fromEntries(["uz", "ru", "cyr", "kr", "en"].map(lang =>
                        ["text_" + lang, row["title_" + lang] || (lang === "uz" ? row.code : null)]));
                })}));
                changed(true);
            }));
        }
        inspector.append(button("+ Sarlavha qatori", () => {
            if (!layout.header?.length) layout.header = generatedHeader().map(cells =>
                cells.map(({_column, ...spec}) => spec));
            const cells = [{text_uz: ""}];
            layout.header.push(cells);
            dirty = true;
            focus("layout-cell", cells[0], {cells, band: "header"});
        }), button("+ Izoh qatori", () => {
            if (!layout.body?.length) layout.body = generatedBody().map(entry => ({...entry, cells:
                entry.cells.map(({_rowTitle, ...spec}) => spec)}));
            const entry = {cells: [{text_uz: ""}]};
            layout.body.push(entry);
            dirty = true;
            focus("layout-band", entry, {band: "body"});
        }));
        field(details(inspector, "Maket JSON"), "Ko'rinish", data.section, "layout", {json: true,
            after: () => { selected = {group: "layout"}; }, redraw: true});
    }

    function renderLayoutCell(item, {cells, band}) {
        const layout = data.section.layout;
        const editableCells = band === "header" ? layout.header?.includes(cells)
            : layout.body?.some(entry => entry.cells === cells);
        if (!editableCells) {
            inspector.append(element("p", "Bu katak avtomatik maketdan olingan."));
            return;
        }
        const disabled = !can("section", data.section);
        if (!item.column) titles(inspector, item, !disabled, "text", 30000);
        if (band === "body") {
            field(inspector, "Ustun havolasi", item, "column", {disabled, redraw: true,
                options: [["", "Statik matn"], ...columnsSorted().map(col => [col.key, label(col, "title", col.key)])],
                after: value => { if (!value) delete item.column; }});
        }
        for (const [key, title] of [["colspan", "Birlashtirilgan ustunlar"], ["rowspan", "Birlashtirilgan satrlar"]]) {
            field(inspector, title, item, key, {type: "number", min: 1, disabled,
                after: value => { if (value == null) delete item[key]; }});
        }
        if (!disabled) {
            inspector.append(button("+ Yoniga katak", () => {
                const next = {text_uz: ""};
                cells.splice(cells.indexOf(item) + 1, 0, next);
                dirty = true;
                focus("layout-cell", next, {cells, band});
            }), button("Katakni o'chirish", () => {
                cells.splice(cells.indexOf(item), 1);
                if (!cells.length && band === "header") layout.header.splice(layout.header.indexOf(cells), 1);
                dirty = true;
                focus("layout");
            }, "fc-danger"));
        }
    }

    function renderBand(item) {
        const cells = item.cells;
        if (!can("section", data.section)) return;
        inspector.append(button("+ Katak", () => {
            const cell = {text_uz: ""};
            cells.push(cell);
            dirty = true;
            focus("layout-cell", cell, {cells, band: "body"});
        }), button("Izoh qatorini o'chirish", () => {
            const body = data.section.layout.body;
            body.splice(body.indexOf(item), 1);
            dirty = true;
            focus("layout");
        }, "fc-danger"));
    }

    function renderRuleList(parent) {
        if (!data.rules.length) parent.append(element("p", "Qoida qo'shilmagan.", "fc-empty"));
        const list = element("div", null, "fc-list");
        for (const rule of [...data.rules].sort((a, b) => a.order - b.order)) {
            const title = choices.rules_kind.find(([kind]) => kind === rule.kind)?.[1] || rule.kind;
            list.append(button([rule.no, title, rule.is_active ? null : "Nofaol"].filter(Boolean).join(" · "),
                () => focus("rules", rule)));
        }
        parent.append(list);
        if (access.rules.add && !preview) parent.append(button("+ Qoida", addRule));
    }

    function ruleBuilder(rule) {
        if (!data.section || !["check", "required", "calc", "lock"].includes(rule.kind)) return;
        const availableRows = rowsSorted().filter(row => row.kind === "fixed"
            && row.code === row.code.trim() && !["all", "*"].includes(row.code) && !row.code.endsWith("*")
            && !/^\d+\s*[-÷]\s*\d+$/.test(row.code));
        const availableCols = columnsSorted().filter(col => /^g[1-9]\d*$/.test(col.key)
            && col.role !== "row_code" && (rule.kind !== "calc" || col.value_type === "number"));
        if (!availableRows.length || !availableCols.length) return;
        const panel = element("div", null, "fc-rule-builder");
        panel.append(element("strong", "Kataklardan qoida tuzish"));
        function pick(title, current) {
            const group = element("fieldset");
            group.append(element("legend", title));
            const row = selectInput([["", "Satr"], ...availableRows.map(row =>
                [row.code, row.code + " · " + label(row)])], current?.r);
            const col = selectInput([["", "Ustun"], ...availableCols.map(col =>
                [col.key, col.key + " · " + label(col)])], current?.c);
            row.setAttribute("aria-label", title + ": satr");
            col.setAttribute("aria-label", title + ": ustun");
            group.append(row, col);
            panel.append(group);
            return () => row.value && col.value ? {r: row.value, c: col.value} : null;
        }
        const first = pick("Asosiy katak", rule.spec.left || rule.spec.target);
        let comparison, others = [];
        if (rule.kind === "check") {
            comparison = selectInput(["=", "!=", ">", ">=", "<", "<="].map(op => option(op, op)), rule.spec.op || ">=");
            comparison.setAttribute("aria-label", "Taqqoslash");
            panel.append(comparison);
            others = [pick("Taqqoslanadigan katak", rule.spec.right)];
        }
        if (rule.kind === "calc") {
            const terms = Array.isArray(rule.spec.value) ? [...rule.spec.value] : [null, null];
            const add = () => others.push(pick("Yig'indi hadi " + (others.length + 1), terms[others.length]));
            terms.forEach(add);
            panel.append(button("+ Had", () => {
                add();
                panel.append(panel.querySelector("[data-apply]"));
            }));
        }
        const apply = button("Qoidani qo'llash", () => {
            const target = first();
            const references = others.map(get => get());
            if (!target || references.some(ref => !ref)) {
                message("Qoida uchun kataklarni tanlang.", true);
                return;
            }
            if (rule.kind === "calc" && references.some(ref => ref.r === target.r && ref.c === target.c)) {
                message("Natija katagi yig'indiga qo'shilmaydi.", true);
                return;
            }
            if (Object.keys(rule.spec).length && !window.confirm("EL ifodasi vizual tanlov bilan almashtirilsinmi?")) return;
            if (rule.kind === "check") rule.spec = {left: target, op: comparison.value || ">=", right: references[0]};
            else if (rule.kind === "calc") rule.spec = {target, value: references};
            else rule.spec = {target};
            changed(true);
        }, "fc-primary");
        apply.dataset.apply = "";
        panel.append(apply);
        inspector.append(panel);
    }

    function renderRule(item) {
        const edit = can("rules", item);
        const opts = {disabled: !edit};
        field(inspector, "Qoida raqami", item, "no", {...opts, max: 32});
        field(inspector, "Turi", item, "kind", {...opts, options: choices.rules_kind, redraw: true});
        field(inspector, "Darajasi", item, "severity", {...opts, options: choices.severity});
        field(inspector, "Tartib", item, "order", {...opts, type: "number"});
        field(inspector, "Faol", item, "is_active", {...opts, type: "checkbox"});
        field(inspector, "Izoh majburiy", item, "needs_comment", {...opts, type: "checkbox"});
        if (edit) ruleBuilder(item);
        const advanced = details(inspector, "EL qoidasi (JSON)");
        advanced.open = Object.keys(item.spec).length === 0 && !inspector.querySelector(".fc-rule-builder");
        field(advanced, "Ifoda", item, "spec", {...opts, json: true});
        field(advanced, "Izoh", item, "note", {...opts, multiline: true});
        if (item.id ? access.rules.delete && !preview : edit) {
            inspector.append(button("O'chirish", () => remove("rules", item), "fc-danger"));
        }
    }

    function renderInspector() {
        inspector.replaceChildren();
        if (!data || preview) {
            inspector.append(element("p", preview ? "Tahrirlash uchun ko'rikni yoping." : "Bo'limni tanlang.", "fc-empty"));
            return;
        }
        const {group, item, extra} = selected;
        const names = {section: "Bo'lim sozlamalari", rows: "Satr sozlamalari", columns: "Ustun sozlamalari",
            "rows-list": "Satrlar", "columns-list": "Ustunlar", cell: "Katak sozlamalari", layout: "Jadval maketi",
            "layout-cell": "Maket katagi", "layout-band": "Izoh qatori", rules: "Qoida", "rules-list": "Qoidalar"};
        byId("fc-inspector-title").textContent = names[group];
        if (["rows", "columns", "rules"].includes(group)) {
            inspector.append(button("‹ Ro'yxat", () => focus(group + "-list")));
        }
        if (group === "section") renderSection();
        else if (group === "rows" || group === "columns") renderEntity(group, item);
        else if (group === "rules") renderRule(item);
        else if (group === "rules-list") renderRuleList(inspector);
        else if (group === "cell") renderCell(item, extra);
        else if (group === "layout") renderLayout();
        else if (group === "layout-cell") renderLayoutCell(item, extra);
        else if (group === "layout-band") renderBand(item);
        else {
            const isRows = group === "rows-list";
            const list = element("div", null, "fc-list");
            const search = element("input");
            search.type = "search";
            search.placeholder = "Kod yoki nom";
            search.setAttribute("aria-label", "Ro'yxatdan qidirish");
            const entries = isRows ? rowsSorted() : [...columnsSorted(), ...columnsSorted("child")];
            const drawList = () => {
                list.replaceChildren();
                const query = search.value.trim().toLocaleLowerCase();
                for (const item of entries) {
                    const text = [item.code || item.key, label(item), item.scope === "child" ? "Ichki" : ""]
                        .filter(Boolean).join(" · ");
                    if (text.toLocaleLowerCase().includes(query)) list.append(button(text,
                        () => focus(isRows ? "rows" : "columns", item)));
                }
            };
            search.addEventListener("input", drawList);
            inspector.append(search, list);
            drawList();
        }
    }

    function render() {
        updateSave();
        renderSections();
        renderCanvas();
        renderInspector();
    }

    byId("fc-section-add").addEventListener("click", () => load("new"));
    byId("fc-submit-rules").addEventListener("click", () => load("submit"));
    language.addEventListener("change", renderCanvas);
    byId("fc-preview").addEventListener("click", event => {
        if (!inspectorValid()) return;
        preview = !preview;
        event.currentTarget.setAttribute("aria-pressed", String(preview));
        event.currentTarget.textContent = preview ? "Tahrirga qaytish" : "Ko'rik";
        render();
    });
    window.addEventListener("beforeunload", event => {
        if (dirty || inspector.querySelector(":invalid")) event.preventDefault();
    });
    renderSections();
    const initial = new URLSearchParams(location.search).get("section");
    if (sections.some(section => section.id === initial) || initial === "submit") load(initial);
    else if (sections.length) load(sections[0].id);
    else if (access.section.add) load("new");
    else {
        message("Bo'limlar mavjud emas.");
        renderInspector();
    }
})();
