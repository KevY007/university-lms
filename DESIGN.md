# UniLMS design system

Mode: **Operate** (an app people work in all day). Familiar patterns, dense where tasks need it, warm and quiet.

## World

A registrar's office rather than a tech product: cream paper, umber ink, a kraft-paper sidebar, ruled ledger tables, a single bottle-green accent used like a library desk lamp's shade. Flat throughout. **No gradients, no glows, no glass/blur, no neon, no coloured drop-shadow halos.** Light only; there is no dark mode.

Avoid the default "AI cream" look: no terracotta accent, no italic display serif, no tracked-uppercase eyebrow over every section, no repeated icon-heading-text card grids as page structure.

## Colour roles (defined in `frontend/src/app/css/main.css` and `_palette.css`)

Tailwind's colour families are remapped to six warm scales, so existing classes keep meaning:

| Role | Tailwind families that map to it | Use |
|---|---|---|
| paper / ink (neutrals) | gray, slate, zinc, neutral, stone | text, borders, fills |
| accent, bottle green `#2f5d4a` (`blue-600`, token `accent`) | blue, indigo, violet, purple, sky, cyan, teal, fuchsia | primary action, links, selection, information |
| brick `#9a432e` | red, rose, pink | danger, destructive, overdue |
| moss `#5c6c1f` | green, emerald, lime | success |
| ochre `#8f6914` | yellow, amber | warning |
| sienna | orange | secondary warning |

Named tokens: `bg-paper` (page `#f4ecdc`), `bg-white` (raised paper `#fcf9f2`, cards), `bg-kraft` (sidebar `#d9c6a0`), `text-ink` (`#231b13`), `border-gray-200` (hairline). Body text is ink; secondary text is `gray-600`/`gray-700` (never lighter than `gray-500`, which is the minimum for 4.5:1 on paper). The accent is for primary actions, the current location and links only, never decoration. Information, success, warning and danger each get one hue; never rely on colour alone (pair with a label or icon).

Charts: use the scales above (accent green, moss, ochre, sienna, brick, umber) in that order; keep series distinguishable by lightness as well as hue.

## Typography

- Headings (h1–h3, card titles): **Literata** (serif), weight 500–600, tight tracking −0.01em, balanced wrapping.
- Everything else (UI, labels, body, tables): **Public Sans**.
- Fixed rem scale, ratio ≈1.2. Labels and table headers: small, semibold, uppercase tracking only in table headers. Numbers in tables use tabular figures.
- Prose measure ≤ 75ch.

## Surfaces and shape

- Page = paper. Cards = raised paper (`bg-white`) with a 1px `gray-200` hairline, radius 6–8px, **no shadow at rest**. Hover on a clickable card darkens the border only.
- Sidebar = kraft with a hairline right edge; the active row is raised paper and semibold. Top bar = paper with a hairline underneath.
- Tables are ledgers: ruled rows, no zebra, header in small caps-style semibold, row hover `gray-100`. On small screens rows stack.
- Shadows exist only as small offset paper-lifts (`shadow-sm` … `shadow-2xl` remapped to 1–4px offsets). Use them for popovers and modals, never for resting cards.
- Radius tokens are tightened (`rounded-xl` 6px, `rounded-2xl` 8px); `rounded-full` is for avatars and pills only.

## Components

- **Button** (`_components/Button.tsx`, colours in `_lib/colors.ts`): `info` = primary (green), `white` = secondary (paper with border), `contrast` = ink, `danger`/`success`/`warning` as named. Same shape everywhere; focus is a plain 2px accent outline (global `:focus-visible`), never a halo.
- **Avatar**: initials on kraft, round.
- **Forms**: `@tailwindcss/forms` inputs, hairline border, accent focus. Label above, help text below, errors in brick with the recovery named.
- **Status pills**: small, tinted background + same-hue text; at most one or two per row.
- **Loading**: skeletons, not centred spinners. **Empty states** say what the thing is and offer the next action.
- Motion: 150–250ms colour/opacity transitions only; no entrance choreography, no bouncing. `animate-pulse` for skeletons and typing indicators.

## Logo

A flat monogram: bottle-green rounded tile, cream **U**, ochre bookmark ribbon dropping into the counter (a nod to a book and a place marked). Files: `frontend/public/logo.svg` (source), `logo.png`, `og-image.png`, `src/app/icon.png`, `favicon.ico`. Wordmark = "UniLMS" set in Literata semibold, ink on paper (HTML text, not an image). Short form: ULMS.

## Hard rules for new work

1. Use the role tokens/families above; no raw hex except in this file's palette.
2. No `dark:` variants, no gradients, no `backdrop-blur`, no glow rings.
3. One primary button per view region.
4. Cards are not the page structure: prefer ruled sections, tables and lists; use a card only for a self-contained object.
5. Every interactive element has hover, focus-visible, disabled and loading states.

## Naming and navigation

- Roles are shown as **Student**, **Teacher** and **Admin** (the API value for Teacher is `Faculty`; use `roleLabel()`). The operator above all institutions is the **Platform admin**.
- The sidebar is grouped under small section labels (Teaching, People, Institution; Study for students); the platform console has its own menu.
- Labels: Home, Courses, Timetable, Members, Teacher reviews, Rooms, Settings, Activity log, Join a course. The institution's own name and logo head the sidebar; "Powered by UniLMS" sits at its foot.
- Features that belong to an add-on (handwriting verification) are hidden entirely, not disabled, for institutions without it.
