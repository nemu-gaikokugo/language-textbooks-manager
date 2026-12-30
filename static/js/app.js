function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
}

function autoLineBreak(text) {
    if (!text) return text;
    let out = text.replace(/\r\n/g, "\n").replace(/\r/g, "\n");
    out = out.replace(/([.!?])[ \t]+(?=\S)/g, "$1\n");
    out = out.replace(/([。！？])[ \t]*(?=\S)/g, "$1\n");
    return out.trim();
}

document.addEventListener("DOMContentLoaded", () => {
    const appShell = document.getElementById("app-shell");
    const toggleBtn = document.getElementById("sidebar-toggle");
    const sidebar = document.getElementById("app-sidebar");
    const collapseBtn = document.getElementById("sidebar-collapse-btn");
    const expandBtn = document.getElementById("sidebar-expand-btn");

    // Mobile sidebar toggle
    if (toggleBtn && sidebar) {
        toggleBtn.addEventListener("click", () => {
            sidebar.classList.toggle("open");
        });
    }

    // Desktop sidebar collapse/expand with persistence
    if (appShell && collapseBtn) {
        collapseBtn.addEventListener("click", () => {
            appShell.classList.add("sidebar-collapsed");
            localStorage.setItem("ltm_sidebar_collapsed", "1");
        });
    }

    if (appShell && expandBtn) {
        expandBtn.addEventListener("click", () => {
            appShell.classList.remove("sidebar-collapsed");
            localStorage.setItem("ltm_sidebar_collapsed", "0");
        });
    }

    // Auto-submit filter forms on select change
    document.querySelectorAll("form[data-auto-submit] select").forEach((sel) => {
        sel.addEventListener("change", () => {
            sel.form.submit();
        });
    });

    // Tab switching
    document.querySelectorAll("[data-tabs]").forEach((container) => {
        const buttons = container.querySelectorAll("[data-tab-target]");
        const panels = container.querySelectorAll("[data-tab-panel]");
        buttons.forEach((btn) => {
            btn.addEventListener("click", () => {
                const target = btn.dataset.tabTarget;
                buttons.forEach((b) => b.classList.toggle("active", b === btn));
                panels.forEach((p) => p.classList.toggle("active", p.dataset.tabPanel === target));
            });
        });
    });

    // Client-side auto line break buttons
    document.querySelectorAll("[data-auto-linebreak]").forEach((btn) => {
        btn.addEventListener("click", () => {
            const targetId = btn.dataset.autoLinebreak;
            const textarea = document.getElementById(targetId);
            if (!textarea) return;
            textarea.value = autoLineBreak(textarea.value);
            textarea.focus();
        });
    });

    // Ctrl+Enter submit for forms marked with data-ctrl-enter-submit
    document.querySelectorAll("form[data-ctrl-enter-submit]").forEach((form) => {
        form.addEventListener("keydown", (event) => {
            if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
                const tag = event.target ? event.target.tagName : "";
                if (tag === "TEXTAREA" || tag === "INPUT") {
                    event.preventDefault();
                    form.requestSubmit();
                }
            }
        });
    });
});
