# Design Tokens

All tokens use semantic CSS custom property naming (`--gf-*`) and support both Left-to-Right (LTR) and Right-to-Left (RTL) logical styling, light mode (default for print & daytime audit work), and reduced-motion preferences.

---

## 1. Color Tokens

### Neutral & Brand Surfaces
| Token | Hex Value | Usage | Contrast Target |
| :--- | :--- | :--- | :--- |
| `--gf-bg-canvas` | `#F8FAFC` | Page background canvas | — |
| `--gf-bg-surface` | `#FFFFFF` | Primary table, panel, and card surfaces | — |
| `--gf-bg-subtle` | `#F1F5F9` | Table headers, collapsed summary strips, code blocks | — |
| `--gf-border-default` | `#CBD5E1` | Hairline dividers, table rules, input borders | `>= 3:1` against surface for interactive controls (`#64748B` focus/input border where required) |
| `--gf-border-strong` | `#64748B` | Form input outlines & active control borders | `>= 3:1` on `#FFFFFF` (`5.74:1` actual) |
| `--gf-text-primary` | `#0F172A` | Primary headings, body text, metric values | `17.8:1` on `#FFFFFF` |
| `--gf-text-secondary` | `#334155` | Subtitles, metadata labels, secondary copy | `11.5:1` on `#FFFFFF` |
| `--gf-text-muted` | `#475569` | Captions, timestamps, helper text | `8.3:1` on `#FFFFFF` (`>= 4.5:1` AA) |
| `--gf-brand-primary` | `#3730A3` (Dashboard) / `#0F4C5C` (Stage 4 HTML) | Primary brand wordmark/tab/button accent (`#3730A3` aligned with `genflow-mark.png` in Stage 5 dashboard; `#0F4C5C` legacy static HTML token) | `>= 9.4:1` on `#FFFFFF` |
| `--gf-brand-primary-hover` | `#312E81` (Dashboard) / `#0B3945` (Static HTML) | Hover/active state for primary actions | `>= 11.4:1` on `#FFFFFF` |
| `--gf-brand-accent` | `#4F46E5` (Dashboard) | Secondary interactive highlight, selected borders, active ring accent | `6.29:1` on `#FFFFFF` |
| `--gf-brand-tint` | `#EEF2FF` (Dashboard) | Subtle selection & highlight surface background | — |
| `--gf-focus-ring` | `#3730A3` (Dashboard) / `#0369A1` (Static HTML) | Keyboard `:focus-visible` 2px solid outline + 2px offset | `>= 5.8:1` on `#FFFFFF` |

### Semantic Status Tokens (Always Paired with Icon + Text Label)
Each status defines foreground text (`-fg`), subtle surface fill (`-bg`), and border (`-border`), ensuring text contrast `>= 7:1` (exceeds WCAG 2.2 AA `4.5:1`) and clear visual separation between `NOT_ASSESSED` and `PASS`:

| Status | Foreground (`-fg`) | Background (`-bg`) | Border (`-border`) | Icon Shape |
| :--- | :--- | :--- | :--- | :--- |
| **`FAIL`** | `#991B1B` (Deep Crimson) | `#FEF2F2` | `#DC2626` | Octagon with `X` |
| **`REVIEW`** | `#92400E` (Deep Amber) | `#FFFBEB` | `#D97706` | Triangle with `!` |
| **`NOT_ASSESSED`** | `#334155` (Neutral Slate) | `#F1F5F9` | `#64748B` (dashed/solid) | Circle with `—` (dashed ring) |
| **`PASS`** | `#065F46` (Deep Forest) | `#ECFDF5` | `#059669` | Circle with Checkmark |

> **Critical Rule:** `NOT_ASSESSED` uses **neutral slate** (`#334155` / `#F1F5F9`) — never green or teal — so it cannot be mistaken for `PASS`.

---

## 2. Typography Tokens

### Font Stacks (Zero External Font Downloads; Global Script Fallback)
* `--gf-font-sans`: `system-ui, -apple-system, "Segoe UI", Roboto, "Noto Sans", "Noto Sans Arabic", "Noto Sans SC", "Noto Sans JP", "Helvetica Neue", Arial, sans-serif`
* `--gf-font-mono`: `ui-monospace, "SFMono-Regular", Menlo, Monaco, Consolas, "Liberation Mono", "Courier New", monospace`

### Type Scale (Relative `rem` Units for User Zoom Compatibility)
| Token | Size (`rem` / `px` base 16) | Weight | Line Height | Usage |
| :--- | :--- | :--- | :--- | :--- |
| `--gf-text-2xl` | `1.5rem` (24px) | `650` / `700` | `1.25` | Report / dashboard main title |
| `--gf-text-xl` | `1.25rem` (20px) | `600` | `1.3` | Major section headings (`h2`) |
| `--gf-text-lg` | `1.0625rem` (17px) | `600` | `1.35` | Subsection headings (`h3`), KPI figures |
| `--gf-text-base` | `0.9375rem` (15px) | `400` | `1.55` | Body copy, table cells, reason text |
| `--gf-text-sm` | `0.8125rem` (13px) | `500` | `1.45` | Metadata labels, table headers, badges |
| `--gf-text-xs` | `0.75rem` (12px) | `500` | `1.4` | Code tags, `ReasonCode` pills, footnotes |

* **Numeric Alignment**: All table counts, byte sizes, SHA prefixes, and percentages apply `font-variant-numeric: tabular-nums`.

---

## 3. Spacing, Radius & Layout Tokens

### Spacing Scale (4px Base Grid)
* `--gf-space-1`: `0.25rem` (4px)
* `--gf-space-2`: `0.5rem` (8px)
* `--gf-space-3`: `0.75rem` (12px)
* `--gf-space-4`: `1rem` (16px)
* `--gf-space-5`: `1.5rem` (24px)
* `--gf-space-6`: `2rem` (32px)
* `--gf-space-8`: `3rem` (48px)

### Border Radius & Elevation
* `--gf-radius-sm`: `4px` (badges, code tags)
* `--gf-radius-md`: `6px` (inputs, buttons, disclosures)
* `--gf-radius-lg`: `8px` (summary strips, tables, inspector drawers)
* `--gf-shadow-none`: `none` (default flat hairline borders for print/clean UI)
* `--gf-shadow-drawer`: `0 8px 24px rgba(15, 23, 42, 0.12)` (dashboard overlay drawer only)

### Layout Grid & Responsive Breakpoints
* `--gf-container-max`: `1360px` (`85rem`) centered container with `1rem` (`16px`) inline padding on mobile and `2rem` (`32px`) on desktop.
* **Breakpoints**:
  * `xs` (`< 640px`): Single-column stacked KPIs, card-stacked document rows.
  * `md` (`>= 768px`): 2x2 KPI grid, horizontal compact table with secondary columns collapsed into expandable details.
  * `lg` (`>= 1024px`): 4-column summary strip, full document inventory table + side-by-side detail drawer (dashboard).
  * `xl` (`>= 1280px`): Full-width diagnostic table with comfortable reason-summary column.

---

## 4. Motion Tokens
* `--gf-transition-fast`: `120ms ease-out` (focus rings, drawer open, hover tint).
* `@media (prefers-reduced-motion: reduce)`: Forces `--gf-transition-fast: 0ms` and disables all smooth scrolling and transitions.
