---
name: drawio-architecture-style
description: >-
  Enforces consistent layout, padding, rounded shapes, color palette, typography,
  connector routing, logo proportions, and light-theme SVG export for Draw.io
  architecture diagrams in this repository. Use when creating, editing, or reviewing
  any .drawio diagram or regenerating docs/assets/logical-architecture.svg.
---

# Draw.io Architecture Diagram Style Guide

Follow these design tokens and workflow rules whenever creating or modifying `.drawio` diagrams (such as `docs/diagrams/logical-architecture.drawio`) or exporting SVGs.

## 1. Canvas, Framing & Spacing

- **Page Bounds**: Set `pageWidth` and `pageHeight` on `<mxGraphModel>` so all cells fit inside the page with `>= 20 px` outer margin (e.g., `1740×800` for `docker_stack` at `30, 90, 1680×680`).
- **Banner**: Center horizontally on `pageWidth`; `height=44`, `y=20`, `arcSize=16`.
- **Outer Stack (`docker_stack`)**: `30 px` outer margin, `28 px` inner horizontal/bottom margin, `48 px` top margin (to clear `docker_logo` `48×48` and `docker_title` `height=28`).
- **Tier & Card Gaps**:
  - Cross-tier gap (e.g., Place 1 ↔ Place 2, or Facility ↔ Carrier WAN): `>= 80 px` (`100 px`+ for multi-line labels).
  - Inter-card gap with an edge label: `>= 56 px` horizontal, `>= 50 px` vertical.
  - Sub-boxes stacked inside a service card: `14 px`–`16 px` vertical gap, `18 px`–`20 px` side padding.
- **Border Clearance**: Never route an edge segment or place a label directly along a container/room/rack border; keep routed segments at least `20 px` clear of any box outline.

## 2. Color Palette & Borders

| Role | Fill (`fillColor`) | Stroke (`strokeColor`) | Font (`fontColor`) |
|---|---|---|---|
| **Banner** | `#3B82F6` | `none` | `#FFFFFF` |
| **Outer Stack** | `#F8FAFC` | `#2563EB` (`strokeWidth=2;dashed=1;dashPattern=8 6`) | — |
| **Stack Title Pill** | `#EFF6FF` | `#BFDBFE` | `#1D4ED8` |
| **Place 1 (Edge/Local) Tier** | `#FFFBEB` | `#D97706` (`strokeWidth=2;dashed=1`) | `#B45309` |
| **Place 1 Cards** | `#FFFFFF` | `#FCD34D` (`strokeWidth=1.5;shadow=1`) | `#0F172A` / default |
| **Place 2 (External) Tier** | `#EEF2FF` | `#4F46E5` (`strokeWidth=2;dashed=1`) | `#3730A3` |
| **Place 2 Cards & DBs** | `#FFFFFF` | `#C7D2FE` (`strokeWidth=1.5;shadow=1`) | `#0F172A` / default |
| **Ingress Tiers (Caddy & Clients)** | `#ECFDF5` | `#059669` (`strokeWidth=2;dashed=1`) | `#047857` |
| **Ingress & Client Cards** | `#FFFFFF` | `#A7F3D0` (`strokeWidth=1.5;shadow=1`) | `#0F172A` / default |
| **Internal Sub-boxes** | `#F8FAFC` | `#CBD5E1` | Title default, Sub `#64748B` |
| **Badges (Amber / Teal / Blue / Emerald)** | `#FEF3C7` / `#CCFBF1` / `#DBEAFE` / `#D1FAE5` | `#FCD34D` / `#5EEAD4` / `#93C5FD` / `#6EE7B7` | `#B45309` / `#0F766E` / `#1E40AF` / `#065F46` |

### Outline Semantics (Dashed vs. Solid)

| Visual Style | Meaning / When to Use | Examples |
|---|---|---|
| **Dashed (`dashed=1;strokeWidth=2;dashPattern=8 6;`)** | **Outer Logical / Virtual Stack Perimeters** — top-level virtualized deployment boundaries | `docker_stack` |
| **Dashed (`dashed=1;strokeWidth=2;`)** | **Logical Network Tiers & Untrusted External Clouds** — virtual network zones or external carrier clouds that are not physical facilities or owned hardware | `edge_tier`, `cloud_tier`, `onsite_ingress_tier`, `prod_tier`, `isp_card` |
| **Solid (`strokeWidth=2;`)** | **Physical Facilities / Sites** — real-world buildings or data center sites | `bldg1_zone`, `dc_zone` |
| **Solid (`strokeWidth=1.5;`)** | **Physical Rooms & Racks** — enclosed rooms, closets, or server racks | `mdp_room`, `office_room`, `mdf_room`, `dc_rack` |
| **Solid (`strokeWidth=1.5;shadow=1;fillColor=#FFFFFF;`)** | **Concrete Services or Physical Hardware** — deployable containers, servers, routers, sensors, or client devices | `collector_card`, `gw_card`, `pg_card`, `esp32_card`, `router_card`, `vps_card` |
| **Solid Flat (`strokeWidth=1;`, no `shadow=1`)** | **Internal Sub-components & Callout/Note Boxes** — modules inside a card or safety/operational notes | `col_mqtt`, `ext_grpc_box`, `hv_lv_note`, `ups_note`, `dc_rack_note` |

## 3. Rounded Boxes & Card Padding

- **Corner Radius (`arcSize`) Scale**:
  - `4`: Outer tiers (`docker_stack`, `edge_tier`, `cloud_tier`)
  - `6`: Sub-tiers (`onsite_ingress_tier`, `prod_tier`) and multi-box service cards (`collector_card`, `gw_card`)
  - `8`: Standard cards (`mosq_card`, `esp32_card`, `pg_card`, `ext_pg_card`, Caddy/Client cards)
  - `10`: Internal sub-boxes (`col_*`, `ext_*_box`)
  - `16`: Banner (`banner`)
  - `25`: Title pills (`docker_title`)
  - `50`: Pill badges (`*_badge`, `gw_b1`)
- **Card Internal Padding**: Keep `>= 12 px` (`10 px` hard minimum) between card edges and all child logos, texts, and badges.
- **Service Card Headers (`56 px` tall)**: Place logo at `left + 16 px` and header text with `align=right;spacingRight=16;` so text never crowds the logo.
- **Pill Badges**: Fixed `height=24`, `fontSize=11;fontStyle=1;arcSize=50;`.
- **Clean XML**: Never leave `1×1` orphaned/empty `mxCell` elements in the diagram.

## 4. Typography

- **Font Family**: Use Draw.io's default sans-serif (omit `fontFamily=...`) for consistent cross-platform SVG rendering without missing-font fallback.
- **Font Size Scale**:
  - Banner: `fontSize=18;fontStyle=1;`
  - Tier headers: `fontSize=13;fontStyle=1;verticalAlign=top;spacingTop=10;`
  - Card titles: `fontSize=13;` with `<b>...</b>`
  - Sub-box titles: `fontSize=12;` with `<b>...</b>`
  - Subtitles: inline `<font color='#475569' style='font-size:11px'>...</font>` (or `#64748B` inside sub-boxes)
  - Badges & Edge labels: `fontSize=11;fontStyle=1;`

## 5. Service Metadata & Plain-Language Copy

- **Hostnames**: Put only the internal hostname (e.g., `postgres.site.internal`) in card subtitles—never append `:port` to one database card and omit it on another.
- **Ports**:
  - Single-purpose infrastructure cards (broker, reverse proxy): use a pill badge (`Port 1883`, `Ports 80 / 443`).
  - Multi-port application services (`external-service`): show `(:<port>)` in each sub-box title; do **not** add a duplicate summary port badge above the sub-boxes.
  - Connectors: label service-to-service ports on the edge (`:1883`, `:5432`, `:8000`, `:8080`, `:443`).
- **Volumes**: Use blue pill badges (`#DBEAFE`) exclusively for persistent Docker volume names on database cards.
- **Plain-Language Copy**: Omit library/framework internals (`paho-mqtt`, `Pydantic`, `tenacity`), wire flags (`h2c`), and raw RPC/class names (`Async Repository`, `Outbox DB`, `Bidi Streams`, `Pub/Sub`). Describe what each component does in short, plain text.

## 6. Logos & Embedded Images

- Crop excess transparent padding from source PNGs before embedding so the visible mark fills the image bounds cleanly.
- Size `mxGeometry` to match the cropped image's natural aspect ratio (`20–22 px` height in `56 px` headers; `36–54 px` in cards).

## 7. Arrows & Connectors

- Base style: `edgeStyle=orthogonalEdgeStyle;rounded=1;html=1;strokeWidth=2;`
- Always include:
  - Explicit port anchors: `exitX=...;exitY=...;exitDx=0;exitDy=0;entryX=...;entryY=...;entryDx=0;entryDy=0;`
  - Label styling: `fontSize=11;fontStyle=1;labelBackgroundColor=#FFFFFF;labelBorderColor=none;`
  - Tier-matched `strokeColor` and `fontColor` (Amber `#B45309`, Indigo `#4338CA`/`#1E1B4B`, Emerald `#047857`/`#065F46`, Wired LAN Blue `#2563EB`/`#1D4ED8`).
- Use explicit `<Array as="points">` waypoints when routing across tiers so bends stay in open gaps and never overlap perpendicular edge labels.

### Arrow Semantics (Dashed vs. Solid, Thickness & Arrowheads)

| Visual Style | Meaning / When to Use | Examples |
|---|---|---|
| **Solid, `strokeWidth=2`** | **Wired / Local / Direct Connections** — physical cables (AC, UART, Cat6, SFP+) or same-site Docker/LAN calls | `e_mains_pzem`, `e_ap_router`, `e1`, `e2`, `e3`, `e6`, `e7`, `e8`, `e10`, `e11` |
| **Dashed (`dashed=1`), `strokeWidth=2`** | **Wireless / RF Air Links** — 2.4 GHz Wi-Fi RF, 4G/5G / Broadband client access | `e_esp32_ap`, `e_op_ap`, `e_remote_isp` |
| **Solid, `strokeWidth=2.5`** | **Primary Cross-Site / WAN Backbone** — main encrypted cross-site tunnel or primary carrier WAN uplink | `e5`, `e_ont_isp`, `e_isp_dcfw` |
| **Single Arrowhead** (`endArrow=classic`) | **Unidirectional Flow** — one-way power, sensor telemetry, or proxy request | `e_mains_pzem`, `e_pzem_esp32`, `e1` |
| **Double Arrowhead** (`startArrow=classic;endArrow=classic;startFill=1;`) | **Bidirectional Link / Duplex Stream** — Ethernet/WAN links, DB read/write, or bidirectional gRPC streams | `e_router_ont`, `e_ont_isp`, `e3`, `e8`, `e5` |

## 8. Validation & SVG Export Workflow

1. **Validate the `.drawio` XML** using [validate_drawio.py](./scripts/validate_drawio.py):
   ```powershell
   python .agents/skills/drawio-architecture-style/scripts/validate_drawio.py docs/diagrams/logical-architecture.drawio
   ```
2. **Export Light-Theme SVG with Outer White Padding** via Draw.io Desktop:
   ```powershell
   Start-Process -FilePath "C:\Program Files\draw.io\draw.io.exe" -ArgumentList "--export","--format","svg","--theme","light","--border","32","--embed-svg-images","--output","docs/assets/logical-architecture.svg","docs/diagrams/logical-architecture.drawio" -Wait -NoNewWindow
   ```
   - `--theme light` prevents dark-mode `light-dark(...)` adaptation.
   - `--border 32` ensures a `32 px` white margin around the outermost border.
3. **Ensure Trailing Newline**: Verify both `.drawio` and `.svg` end with `\n` so `end-of-file-fixer` pre-commit hooks pass.
