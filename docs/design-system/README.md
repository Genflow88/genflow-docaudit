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
* **Official Brand Asset (Stage 5)**: `assets/brand/genflow-mark.png` (`124x126` RGBA PNG, hexagonal blue-violet aperture mark supplied by Genflow Consulting; packaged into wheel builds at `genflow_docaudit/dashboard/static/genflow-mark.png`).
* **Presentation Rules**: Render `genflow-mark.png` at native proportions (e.g., `36x37` on a neutral dark badge container `#0F172A`) paired with the `Genflow DocAudit` wordmark and separate attribution:
  > **Genflow DocAudit — powered by Docling**
* **Fallback & Integrity**: Never modify logo proportions, geometry, or colors, never load from a remote URL, and fall back gracefully to text-only rendering if the optional asset is unavailable at runtime.

### Upstream Attribution Boundaries
* Always include the attribution phrase **`Genflow DocAudit — powered by Docling`** in report headers/footers and documentation.
* **Do NOT** use the Docling logo without explicit authorization from the upstream Docling project.
* **Do NOT** imply that Docling authors endorse, maintain, or own Genflow DocAudit.

---

## 3. Design System Contents

* [design-tokens.md](design-tokens.md) — Color palette, WCAG contrast pairs, typography stacks, spacing scale, layout grid, breakpoints, elevation, borders, and motion tokens.
* [component-specifications.md](component-specifications.md) — Iconography, status badges, KPI summary strip, review queue, accessible data tables, progressive disclosure panels, empty/error/loading states, tooltips, and data visualization conventions.
