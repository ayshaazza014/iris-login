const portalPopovers = document.querySelectorAll("[data-portal-popover]");

for (const popover of portalPopovers) {
    popover.addEventListener("toggle", () => {
        if (!popover.open) return;
        for (const other of portalPopovers) {
            if (other !== popover) other.open = false;
        }
    });

    popover.addEventListener("keydown", (event) => {
        if (event.key !== "Escape" || !popover.open) return;
        event.preventDefault();
        popover.open = false;
        popover.querySelector("summary").focus();
    });

    popover.addEventListener("click", (event) => {
        const link = event.target.closest('a[href^="#"]');
        const target = link && document.getElementById(link.hash.slice(1));
        if (target) {
            target.tabIndex = -1;
            target.focus();
            popover.open = false;
        }
    });
}

document.addEventListener("click", (event) => {
    for (const popover of portalPopovers) {
        if (!popover.contains(event.target)) popover.open = false;
    }
});
