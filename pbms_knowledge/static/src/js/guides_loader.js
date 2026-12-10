/** @odoo-module **/
import {templates} from "@web/core/assets";

// Reads the Knowledge content from static/src/xml/guides_content.xml.
// That file is part of the page's asset bundle, so this is static data held in the browser:
// no server, ORM or API call is made. Content is edited only in the XML file.

let library = null;

function text(el) {
    return ((el && el.textContent) || "").replace(/\s+/g, " ").trim();
}

function children(el, tag) {
    return [...el.children].filter((c) => c.tagName === tag);
}

export function getLibrary() {
    if (library) {
        return library;
    }
    const root = templates.querySelector('[t-name="pbms_knowledge.Library"]');
    if (!root) {
        // Templates not registered yet (only possible very early in page load): try again next time.
        return {CATEGORIES: [], GUIDES: []};
    }
    const CATEGORIES = children(root, "category").map((c) => ({
        id: c.getAttribute("id"),
        title: c.getAttribute("title") || "",
        icon: c.getAttribute("icon") || "",
        blurb: c.getAttribute("blurb") || "",
    }));
    const GUIDES = children(root, "guide").map((g) => {
        const flow = children(g, "chip").map(text);
        return {
            id: g.getAttribute("id"),
            category: g.getAttribute("category"),
            title: g.getAttribute("title") || "",
            roles: g.getAttribute("roles") || "",
            summary: text(children(g, "summary")[0]),
            flow: flow.length ? flow : undefined,
            steps: children(g, "step").map((s) => ({t: s.getAttribute("title") || "", d: text(s)})),
            need: text(children(g, "need")[0]),
            next: text(children(g, "next")[0]),
            issues: children(g, "issue").map(text),
            related: children(g, "related").map(text),
        };
    });
    library = {CATEGORIES, GUIDES};
    return library;
}
