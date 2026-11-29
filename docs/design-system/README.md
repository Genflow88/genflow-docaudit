# Genflow DocAudit Design System

**Product:** Genflow DocAudit — powered by Docling  
**Owner:** Genflow Consulting  
**Target Standard:** WCAG 2.2 Level AA · International & RTL-Ready · Print & Offline Compatible

---

## 1. Design Philosophy

Genflow DocAudit uses an **editorial diagnostic aesthetic** built for clarity, auditability, and long review sessions:

- **Restrained enterprise clarity**: High-contrast neutral surfaces, crisp hairline borders, tabular numerical alignment, and generous whitespace.
- **No decorative noise**: No neon gradients, glassmorphism, floating hero cards, or gratuitous motion.
- **Semantic precision**: Status colors are strictly muted diagnostic accents paired with distinct geometric icons and explicit text labels.
- **Shared across mediums**: Design tokens map consistently to static HTML reports, the future local dashboard, and terminal severity conventions.

---

## 2. Brand Usage & Attribution Rules

### Wordmark & Logo Direction
* **Approved Logo Asset Check**: No vector/raster Genflow Consulting logo asset exists in the `genflow-docaudit` repository at Stage 3.
* **Temporary Wordmark Direction**: Use a clean **typographic wordmark** (`Genflow` in semibold geometric/sans tracking paired with `DocAudit` in medium weight and a subtle brand-accent rule or square mark), followed by the subtitle:
  > **Genflow DocAudit — powered by Docling**
* **Brand Approval Requirement**: Replace or formalize the temporary typographic wordmark only after Genflow Consulting approves an official SVG logo asset in `docs/design-system/assets/`.

### Upstream Attribution Boundaries
* Always include the attribution phrase **`Genflow DocAudit — powered by Docling`** in report headers/footers and documentation.
* **Do NOT** use the Docling logo without explicit authorization from the upstream Docling project.
* **Do NOT** imply that Docling authors endorse, maintain, or own Genflow DocAudit.

---

## 3. Design System Contents

* [design-tokens.md](design-tokens.md) — Color palette, WCAG contrast pairs, typography stacks, spacing scale, layout grid, breakpoints, elevation, borders, and motion tokens.
* [component-specifications.md](component-specifications.md) — Iconography, status badges, KPI summary strip, review queue, accessible data tables, progressive disclosure panels, empty/error/loading states, tooltips, and data visualization conventions.
